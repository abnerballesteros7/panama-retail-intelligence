BEGIN;

-- The analytical fact, immutable observation snapshot, and row-level import
-- outcome are committed as one PostgreSQL transaction. A lost HTTP response can
-- therefore be resolved by querying csv_import_rows using (import_id, row).
CREATE OR REPLACE FUNCTION private.pri_import_daily_sales_observation(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_product_id bigint,
    p_sale_date date,
    p_quantity_sold numeric,
    p_total_amount numeric,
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
    v_daily_sales_id bigint;
BEGIN
    IF v_actor IS NULL
       OR p_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_product_id IS NULL
       OR p_sale_date IS NULL
       OR p_quantity_sold IS NULL
       OR p_total_amount IS NULL
       OR p_source_row_number IS NULL
       OR p_source_row_number < 2
       OR p_source_row_number > 10001
       OR p_quantity_sold < 0
       OR p_total_amount < 0
       OR p_quantity_sold::text IN ('NaN', 'Infinity', '-Infinity')
       OR p_total_amount::text IN ('NaN', 'Infinity', '-Infinity') THEN
        RAISE EXCEPTION 'Invalid daily sales import observation'
            USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.create')
       OR NOT private.has_permission(p_supermarket_id, 'sales.create') THEN
        RAISE EXCEPTION 'Not authorized to import daily sales for this branch'
            USING ERRCODE = '42501';
    END IF;

    SELECT *
      INTO v_import
      FROM public.csv_imports i
     WHERE i.id = p_import_id
       AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_import.import_type <> 'daily_sales'
       OR v_import.status <> 'processing'
       OR v_import.uploaded_by IS DISTINCT FROM v_actor
       OR v_import.coverage_start IS NULL
       OR v_import.coverage_end IS NULL
       OR p_sale_date < v_import.coverage_start
       OR p_sale_date > v_import.coverage_end THEN
        RAISE EXCEPTION 'Import record, actor, status, branch or declared period mismatch'
            USING ERRCODE = '42501';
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

    INSERT INTO public.daily_sales (
        supermarket_id, product_id, sale_date,
        quantity_sold, total_amount, source
    )
    VALUES (
        p_supermarket_id, p_product_id, p_sale_date,
        p_quantity_sold, p_total_amount, 'csv'
    )
    RETURNING id INTO v_daily_sales_id;

    INSERT INTO public.daily_sales_import_observations (
        import_id, supermarket_id, product_id, sale_date,
        quantity_sold, total_amount, source_row_number, created_by
    )
    VALUES (
        p_import_id, p_supermarket_id, p_product_id, p_sale_date,
        p_quantity_sold, p_total_amount, p_source_row_number, v_actor
    );

    INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number,
        status, target_table, target_record_id, created_by
    )
    VALUES (
        p_import_id, p_supermarket_id, p_source_row_number,
        'committed', 'daily_sales', v_daily_sales_id, v_actor
    );

    RETURN jsonb_build_object(
        'accepted', true,
        'import_id', p_import_id,
        'product_id', p_product_id,
        'sale_date', p_sale_date,
        'source_row_number', p_source_row_number,
        'target_record_id', v_daily_sales_id
    );
END;
$$;

COMMIT;
