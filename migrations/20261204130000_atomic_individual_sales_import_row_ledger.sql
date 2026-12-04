BEGIN;

CREATE OR REPLACE FUNCTION private.pri_import_sale_with_provenance(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_external_id text,
    p_sold_at timestamptz,
    p_source text,
    p_items jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
DECLARE
    v_actor uuid := (SELECT auth.uid());
    v_import public.csv_imports%ROWTYPE;
    v_sale public.sales%ROWTYPE;
    v_sale_id bigint;
    v_total numeric;
    v_item_count integer;
    v_ledger_count integer;
    v_expected_items jsonb;
    v_existing_items jsonb;
    v_existing_rows integer;
    v_duplicate boolean := false;
BEGIN
    IF v_actor IS NULL
       OR p_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_external_id IS NULL
       OR length(btrim(p_external_id)) = 0
       OR length(p_external_id) > 160
       OR p_sold_at IS NULL
       OR p_items IS NULL
       OR jsonb_typeof(p_items) <> 'array'
       OR jsonb_array_length(p_items) = 0
       OR jsonb_array_length(p_items) > 10000 THEN
        RAISE EXCEPTION 'Invalid POS ticket import'
            USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.create')
       OR NOT private.has_permission(p_supermarket_id, 'sales.create') THEN
        RAISE EXCEPTION 'Not authorized to import POS tickets for this branch'
            USING ERRCODE = '42501';
    END IF;

    SELECT *
      INTO v_import
      FROM public.csv_imports i
     WHERE i.id = p_import_id
       AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_import.import_type <> 'individual_sales'
       OR v_import.status <> 'processing'
       OR v_import.uploaded_by IS DISTINCT FROM v_actor THEN
        RAISE EXCEPTION 'Import record, actor, status or branch mismatch'
            USING ERRCODE = '42501';
    END IF;

    SELECT count(*)
      INTO v_item_count
      FROM jsonb_to_recordset(p_items) AS x(
          product_id bigint, quantity numeric, unit_price numeric,
          discount numeric, source_row_number integer
      );

    IF v_item_count <> jsonb_array_length(p_items)
       OR EXISTS (
            SELECT 1
              FROM jsonb_to_recordset(p_items) AS x(
                  product_id bigint, quantity numeric, unit_price numeric,
                  discount numeric, source_row_number integer
              )
             WHERE x.product_id IS NULL
                OR x.quantity IS NULL
                OR x.quantity::text IN ('NaN','Infinity','-Infinity')
                OR x.quantity <= 0
                OR x.quantity > 999999999.999
                OR x.quantity <> round(x.quantity, 3)
                OR x.unit_price IS NULL
                OR x.unit_price::text IN ('NaN','Infinity','-Infinity')
                OR x.unit_price < 0
                OR x.unit_price > 999999999999.99
                OR x.unit_price <> round(x.unit_price, 2)
                OR coalesce(x.discount, 0)::text IN ('NaN','Infinity','-Infinity')
                OR coalesce(x.discount, 0) < 0
                OR coalesce(x.discount, 0) > 999999999999.99
                OR coalesce(x.discount, 0) <> round(coalesce(x.discount, 0), 2)
                OR coalesce(x.discount, 0) > x.quantity * x.unit_price
                OR x.source_row_number IS NULL
                OR x.source_row_number < 2
                OR x.source_row_number > 10001
       )
       OR (
            SELECT count(DISTINCT x.source_row_number)
              FROM jsonb_to_recordset(p_items) AS x(
                  product_id bigint, quantity numeric, unit_price numeric,
                  discount numeric, source_row_number integer
              )
          ) <> v_item_count THEN
        RAISE EXCEPTION 'Invalid POS ticket item values or source row numbers'
            USING ERRCODE = '22023';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM jsonb_to_recordset(p_items) AS x(
              product_id bigint, quantity numeric, unit_price numeric,
              discount numeric, source_row_number integer
          )
          LEFT JOIN public.products p
            ON p.id = x.product_id
           AND p.supermarket_id = p_supermarket_id
         WHERE p.id IS NULL
    ) THEN
        RAISE EXCEPTION 'One or more products do not belong to this branch'
            USING ERRCODE = '23503';
    END IF;

    -- Serialize retries and competing imports for the same external POS ticket.
    PERFORM pg_advisory_xact_lock(
        hashtextextended(p_supermarket_id::text || ':' || btrim(p_external_id), 0)
    );

    -- If this import already recorded any of these rows, require the complete
    -- ticket provenance to exist and point to one sale before returning duplicate.
    SELECT count(*)
      INTO v_ledger_count
      FROM public.csv_import_rows r
     WHERE r.import_id = p_import_id
       AND r.source_row_number IN (
           SELECT x.source_row_number
             FROM jsonb_to_recordset(p_items) AS x(
                 product_id bigint, quantity numeric, unit_price numeric,
                 discount numeric, source_row_number integer
             )
       );

    IF v_ledger_count > 0 THEN
        SELECT count(*)
          INTO v_existing_rows
          FROM public.csv_import_rows r
         WHERE r.import_id = p_import_id
           AND r.status = 'committed'
           AND r.target_table = 'sales'
           AND r.target_record_id = (
               SELECT min(r2.target_record_id)
                 FROM public.csv_import_rows r2
                WHERE r2.import_id = p_import_id
                  AND r2.source_row_number IN (
                      SELECT x.source_row_number
                        FROM jsonb_to_recordset(p_items) AS x(
                            product_id bigint, quantity numeric, unit_price numeric,
                            discount numeric, source_row_number integer
                        )
                  )
           )
           AND r.source_row_number IN (
               SELECT x.source_row_number
                 FROM jsonb_to_recordset(p_items) AS x(
                     product_id bigint, quantity numeric, unit_price numeric,
                     discount numeric, source_row_number integer
                 )
           );

        IF v_ledger_count = v_item_count AND v_existing_rows = v_item_count THEN
            SELECT min(r.target_record_id)
              INTO v_sale_id
              FROM public.csv_import_rows r
             WHERE r.import_id = p_import_id
               AND r.source_row_number IN (
                   SELECT x.source_row_number
                     FROM jsonb_to_recordset(p_items) AS x(
                         product_id bigint, quantity numeric, unit_price numeric,
                         discount numeric, source_row_number integer
                     )
               );
            SELECT * INTO v_sale FROM public.sales s WHERE s.id = v_sale_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Previously committed sale record is missing'
                    USING ERRCODE = '55000';
            END IF;
            IF v_sale.supermarket_id <> p_supermarket_id
               OR v_sale.external_id IS DISTINCT FROM btrim(p_external_id) THEN
                RAISE EXCEPTION 'Import source rows are already linked to a different ticket'
                    USING ERRCODE = '55000';
            END IF;
            v_existing_rows := 0;
        ELSE
            RAISE EXCEPTION 'Import ticket has incomplete or conflicting row provenance'
                USING ERRCODE = '55000';
        END IF;
    ELSE
        v_sale_id := NULL;
    END IF;

    SELECT jsonb_agg(
               jsonb_build_object(
                   'product_id', x.product_id,
                   'quantity', x.quantity,
                   'unit_price', x.unit_price,
                   'discount', coalesce(x.discount, 0)
               )
               ORDER BY x.product_id, x.quantity, x.unit_price, coalesce(x.discount, 0)
           ),
           round(sum(x.quantity * x.unit_price - coalesce(x.discount, 0)), 2)
      INTO v_expected_items, v_total
      FROM jsonb_to_recordset(p_items) AS x(
          product_id bigint, quantity numeric, unit_price numeric,
          discount numeric, source_row_number integer
      );

    IF v_sale_id IS NOT NULL THEN
        SELECT jsonb_agg(
                   jsonb_build_object(
                       'product_id', si.product_id,
                       'quantity', si.quantity,
                       'unit_price', si.unit_price,
                       'discount', si.discount
                   )
                   ORDER BY si.product_id, si.quantity, si.unit_price, si.discount
               )
          INTO v_existing_items
          FROM public.sale_items si
         WHERE si.sale_id = v_sale_id
           AND si.supermarket_id = p_supermarket_id;

        IF v_sale.sold_at IS DISTINCT FROM p_sold_at
           OR v_sale.total_amount IS DISTINCT FROM v_total
           OR v_existing_items IS DISTINCT FROM v_expected_items THEN
            RAISE EXCEPTION 'Retry payload does not match the previously committed ticket'
                USING ERRCODE = '55000';
        END IF;

        RETURN jsonb_build_object(
            'sale_id', v_sale_id,
            'duplicate', true,
            'items_inserted', 0,
            'provenance_rows', v_item_count
        );
    END IF;

    SELECT *
      INTO v_sale
      FROM public.sales s
     WHERE s.supermarket_id = p_supermarket_id
       AND s.external_id = btrim(p_external_id)
     FOR UPDATE;

    IF FOUND THEN
        SELECT jsonb_agg(
                   jsonb_build_object(
                       'product_id', si.product_id,
                       'quantity', si.quantity,
                       'unit_price', si.unit_price,
                       'discount', si.discount
                   )
                   ORDER BY si.product_id, si.quantity, si.unit_price, si.discount
               )
          INTO v_existing_items
          FROM public.sale_items si
         WHERE si.sale_id = v_sale.id
           AND si.supermarket_id = p_supermarket_id;

        IF v_sale.sold_at IS DISTINCT FROM p_sold_at
           OR v_sale.total_amount IS DISTINCT FROM v_total
           OR v_existing_items IS DISTINCT FROM v_expected_items THEN
            RAISE EXCEPTION 'External ticket ID already exists with different contents'
                USING ERRCODE = '23505';
        END IF;
        v_sale_id := v_sale.id;
        v_duplicate := true;
    ELSE
        INSERT INTO public.sales (
            supermarket_id, external_id, sold_at, total_amount, source
        )
        VALUES (
            p_supermarket_id, btrim(p_external_id), p_sold_at, v_total,
            coalesce(nullif(btrim(p_source), ''), 'csv')
        )
        RETURNING id INTO v_sale_id;
        v_duplicate := false;

        INSERT INTO public.sale_items (
            sale_id, product_id, quantity, unit_price, discount, supermarket_id
        )
        SELECT v_sale_id, x.product_id, x.quantity, x.unit_price,
               coalesce(x.discount, 0), p_supermarket_id
          FROM jsonb_to_recordset(p_items) AS x(
              product_id bigint, quantity numeric, unit_price numeric,
              discount numeric, source_row_number integer
          );
    END IF;

    INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number,
        status, target_table, target_record_id, created_by
    )
    SELECT p_import_id, p_supermarket_id, x.source_row_number,
           'committed', 'sales', v_sale_id, v_actor
      FROM jsonb_to_recordset(p_items) AS x(
          product_id bigint, quantity numeric, unit_price numeric,
          discount numeric, source_row_number integer
      );

    RETURN jsonb_build_object(
        'sale_id', v_sale_id,
        'duplicate', v_duplicate,
        'items_inserted', CASE WHEN v_duplicate THEN 0 ELSE v_item_count END,
        'provenance_rows', v_item_count,
        'total_amount', v_total
    );
END;
$$;

REVOKE ALL ON FUNCTION private.pri_import_sale_with_provenance(bigint,bigint,text,timestamptz,text,jsonb)
    FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.pri_import_sale_with_provenance(bigint,bigint,text,timestamptz,text,jsonb)
    TO authenticated;

COMMIT;
