BEGIN;

-- Import an absolute stock snapshot as a serialized adjustment, never as an
-- upsert. The row ledger makes a repeated request return the original result.
ALTER TABLE public.csv_import_rows
    DROP CONSTRAINT csv_import_rows_target_table_check;
ALTER TABLE public.csv_import_rows
    ADD CONSTRAINT csv_import_rows_target_table_check
    CHECK (
        target_table IS NULL
        OR target_table IN (
            'products', 'daily_sales', 'sales',
            'inventory', 'inventory_movements', 'price_history'
        )
    );

CREATE OR REPLACE FUNCTION private.pri_import_inventory_snapshot(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_product_id bigint,
    p_stock_quantity numeric,
    p_minimum_stock numeric,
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
    v_inventory_id bigint;
    v_stock_before numeric;
    v_delta numeric;
    v_movement_id bigint;
BEGIN
    IF v_actor IS NULL
       OR p_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_product_id IS NULL
       OR p_stock_quantity IS NULL
       OR p_minimum_stock IS NULL
       OR p_source_row_number IS NULL
       OR p_source_row_number < 2
       OR p_source_row_number > 10001
       OR p_stock_quantity::text IN ('NaN', 'Infinity', '-Infinity')
       OR p_minimum_stock::text IN ('NaN', 'Infinity', '-Infinity')
       OR p_stock_quantity < 0
       OR p_minimum_stock < 0
       OR p_stock_quantity > 99999999999.999
       OR p_minimum_stock > 99999999999.999
       OR p_stock_quantity <> round(p_stock_quantity, 3)
       OR p_minimum_stock <> round(p_minimum_stock, 3) THEN
        RAISE EXCEPTION 'Invalid inventory import snapshot'
            USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.create')
       OR NOT private.has_permission(p_supermarket_id, 'inventory.update') THEN
        RAISE EXCEPTION 'Not authorized to import inventory for this branch'
            USING ERRCODE = '42501';
    END IF;

    SELECT *
      INTO v_import
      FROM public.csv_imports i
     WHERE i.id = p_import_id
       AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_import.import_type <> 'inventory'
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
           AND v_existing.target_table = 'inventory' THEN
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

    INSERT INTO public.inventory (
        supermarket_id, product_id, stock_quantity, minimum_stock
    )
    VALUES (p_supermarket_id, p_product_id, 0, 0)
    ON CONFLICT (supermarket_id, product_id) DO NOTHING;

    SELECT i.id, i.stock_quantity
      INTO v_inventory_id, v_stock_before
      FROM public.inventory i
     WHERE i.supermarket_id = p_supermarket_id
       AND i.product_id = p_product_id
     FOR UPDATE;

    IF v_inventory_id IS NULL THEN
        RAISE EXCEPTION 'Inventory row is not available for this product';
    END IF;

    v_delta := p_stock_quantity - v_stock_before;

    IF v_delta <> 0 THEN
        INSERT INTO public.inventory_movements (
            supermarket_id, product_id, movement_type, quantity_delta,
            reason, reference, created_by
        )
        VALUES (
            p_supermarket_id, p_product_id, 'adjustment', v_delta,
            'Ajuste de saldo mediante importación CSV',
            format('CSV import %s row %s', p_import_id, p_source_row_number),
            v_actor
        )
        RETURNING id INTO v_movement_id;
    END IF;

    UPDATE public.inventory
       SET minimum_stock = p_minimum_stock,
           updated_at = now()
     WHERE id = v_inventory_id;

    INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number,
        status, target_table, target_record_id, created_by
    )
    VALUES (
        p_import_id, p_supermarket_id, p_source_row_number,
        'committed', 'inventory', v_inventory_id, v_actor
    );

    RETURN jsonb_build_object(
        'accepted', true,
        'duplicate', false,
        'import_id', p_import_id,
        'source_row_number', p_source_row_number,
        'target_record_id', v_inventory_id,
        'movement_id', v_movement_id,
        'stock_before', v_stock_before,
        'stock_after', p_stock_quantity
    );
END;
$$;

REVOKE ALL ON FUNCTION private.pri_import_inventory_snapshot(bigint,bigint,bigint,numeric,numeric,integer)
    FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.pri_import_inventory_snapshot(bigint,bigint,bigint,numeric,numeric,integer)
    TO authenticated;

COMMIT;
