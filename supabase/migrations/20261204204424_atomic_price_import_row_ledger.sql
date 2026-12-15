BEGIN;

CREATE OR REPLACE FUNCTION private.pri_import_price_with_provenance(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_product_id bigint,
    p_price numeric,
    p_source text,
    p_source_row_number integer
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
DECLARE
    v_actor uuid := (SELECT auth.uid());
    v_import public.csv_imports%ROWTYPE;
    v_existing public.csv_import_rows%ROWTYPE;
    v_price_id bigint;
BEGIN
    IF v_actor IS NULL
       OR p_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_product_id IS NULL
       OR p_price IS NULL
       OR p_source_row_number IS NULL
       OR p_source_row_number < 2
       OR p_source_row_number > 10001
       OR p_price::text IN ('NaN', 'Infinity', '-Infinity')
       OR p_price <= 0
       OR p_price > 999999999999.99
       OR p_price <> round(p_price, 2)
       OR length(btrim(coalesce(p_source, ''))) > 200 THEN
        RAISE EXCEPTION 'Invalid price import row'
            USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.create')
       OR NOT private.has_permission(p_supermarket_id, 'prices.create') THEN
        RAISE EXCEPTION 'Not authorized to import prices for this branch'
            USING ERRCODE = '42501';
    END IF;

    SELECT *
      INTO v_import
      FROM public.csv_imports i
     WHERE i.id = p_import_id
       AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_import.import_type <> 'prices'
       OR v_import.status <> 'processing'
       OR v_import.uploaded_by IS DISTINCT FROM v_actor THEN
        RAISE EXCEPTION 'Import record, actor, status or branch mismatch'
            USING ERRCODE = '42501';
    END IF;

    SELECT *
      INTO v_existing
      FROM public.csv_import_rows r
     WHERE r.import_id = p_import_id
       AND r.source_row_number = p_source_row_number;

    IF FOUND THEN
        IF v_existing.status = 'committed'
           AND v_existing.target_table = 'price_history' THEN
            RETURN jsonb_build_object(
                'accepted', true,
                'duplicate', true,
                'import_id', p_import_id,
                'source_row_number', p_source_row_number,
                'target_record_id', v_existing.target_record_id
            );
        END IF;
        RAISE EXCEPTION 'Import source row already has a non-committed outcome'
            USING ERRCODE = '55000';
    END IF;

    IF NOT EXISTS (
        SELECT 1
          FROM public.products p
         WHERE p.id = p_product_id
           AND p.supermarket_id = p_supermarket_id
    ) THEN
        RAISE EXCEPTION 'Product does not belong to the import branch'
            USING ERRCODE = '23503';
    END IF;

    INSERT INTO public.price_history (
        supermarket_id, product_id, price, source
    )
    VALUES (
        p_supermarket_id, p_product_id, p_price,
        coalesce(nullif(btrim(p_source), ''), 'csv')
    )
    RETURNING id INTO v_price_id;

    INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number,
        status, target_table, target_record_id, created_by
    )
    VALUES (
        p_import_id, p_supermarket_id, p_source_row_number,
        'committed', 'price_history', v_price_id, v_actor
    );

    RETURN jsonb_build_object(
        'accepted', true,
        'duplicate', false,
        'import_id', p_import_id,
        'source_row_number', p_source_row_number,
        'target_record_id', v_price_id
    );
END;
$$;

REVOKE ALL ON FUNCTION private.pri_import_price_with_provenance(bigint,bigint,bigint,numeric,text,integer)
    FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.pri_import_price_with_provenance(bigint,bigint,bigint,numeric,text,integer)
    TO authenticated;

COMMIT;
