BEGIN;

ALTER TABLE public.csv_import_rows
    DROP CONSTRAINT IF EXISTS csv_import_rows_inventory_provenance_check;
ALTER TABLE public.csv_import_rows
    ADD CONSTRAINT csv_import_rows_inventory_provenance_check
    CHECK (
        (
            inventory_product_id IS NULL
            AND inventory_movement_id IS NULL
            AND inventory_baseline_version IS NULL
            AND inventory_post_version IS NULL
        )
        OR (
            target_table IN ('inventory', 'products')
            AND status = 'committed'
            AND inventory_product_id IS NOT NULL
            AND inventory_baseline_version IS NOT NULL
            AND inventory_post_version IS NOT NULL
            AND inventory_baseline_version >= 0
            AND inventory_post_version >= inventory_baseline_version
            AND (inventory_movement_id IS NULL OR inventory_movement_id > 0)
        )
    );


-- One source row creates the product and any supplied sale price / stock snapshot
-- in one PostgreSQL transaction. The existing csv_import_rows row is the
-- idempotency key for the entire catalog row.
CREATE OR REPLACE FUNCTION private.pri_import_product_catalog_row(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_source_row_number integer,
    p_name text,
    p_sku text DEFAULT NULL,
    p_barcode text DEFAULT NULL,
    p_brand text DEFAULT NULL,
    p_category text DEFAULT NULL,
    p_unit text DEFAULT NULL,
    p_price numeric DEFAULT NULL,
    p_stock_quantity numeric DEFAULT NULL,
    p_minimum_stock numeric DEFAULT NULL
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
    v_product_id bigint;
    v_price_id bigint;
    v_inventory_id bigint;
    v_stock_before numeric;
    v_delta numeric;
    v_movement_id bigint;
    v_sku text := nullif(btrim(p_sku), '');
    v_barcode text := nullif(btrim(p_barcode), '');
    v_barcode_key text;
    v_minimum_stock numeric := coalesce(p_minimum_stock, 0);
    v_baseline_version bigint;
    v_post_version bigint;
    v_fingerprint text;
    v_payload jsonb;
BEGIN
    IF v_actor IS NULL
       OR p_import_id IS NULL OR p_supermarket_id IS NULL
       OR p_source_row_number IS NULL OR p_source_row_number < 2 OR p_source_row_number > 10001
       OR p_name IS NULL OR length(btrim(p_name)) = 0 OR length(btrim(p_name)) > 240
       OR (v_sku IS NOT NULL AND length(v_sku) > 160)
       OR (v_barcode IS NOT NULL AND length(v_barcode) > 160)
       OR (p_brand IS NOT NULL AND length(btrim(p_brand)) > 160)
       OR (p_category IS NOT NULL AND length(btrim(p_category)) > 160)
       OR (p_unit IS NOT NULL AND length(btrim(p_unit)) > 160)
       OR (p_price IS NOT NULL AND (p_price::text IN ('NaN','Infinity','-Infinity') OR p_price <= 0 OR p_price > 999999999999.99 OR p_price <> round(p_price,2)))
       OR (p_stock_quantity IS NOT NULL AND (p_stock_quantity::text IN ('NaN','Infinity','-Infinity') OR p_stock_quantity < 0 OR p_stock_quantity > 99999999999.999 OR p_stock_quantity <> round(p_stock_quantity,3)))
       OR (p_minimum_stock IS NOT NULL AND (p_minimum_stock::text IN ('NaN','Infinity','-Infinity') OR p_minimum_stock < 0 OR p_minimum_stock > 99999999999.999 OR p_minimum_stock <> round(p_minimum_stock,3)))
       OR (p_minimum_stock IS NOT NULL AND p_stock_quantity IS NULL) THEN
        RAISE EXCEPTION 'Invalid product catalog import row' USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.create')
       OR NOT private.has_permission(p_supermarket_id, 'products.create')
       OR (p_price IS NOT NULL AND NOT private.has_permission(p_supermarket_id, 'prices.create'))
       OR (p_stock_quantity IS NOT NULL AND NOT private.has_permission(p_supermarket_id, 'inventory.update')) THEN
        RAISE EXCEPTION 'Not authorized to import the complete product catalog row' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_import
      FROM public.csv_imports i
     WHERE i.id = p_import_id AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND OR v_import.import_type <> 'products'
       OR v_import.status <> 'processing'
       OR v_import.uploaded_by IS DISTINCT FROM v_actor THEN
        RAISE EXCEPTION 'Import record, actor, status or branch mismatch' USING ERRCODE = '42501';
    END IF;

    v_payload := pg_catalog.jsonb_build_object(
        'name', btrim(p_name),
        'sku', v_sku,
        'barcode', v_barcode,
        'brand', nullif(btrim(p_brand), ''),
        'category', nullif(btrim(p_category), ''),
        'unit', nullif(btrim(p_unit), ''),
        'price', p_price,
        'stock_quantity', p_stock_quantity,
        'minimum_stock', p_minimum_stock
    );
    v_fingerprint := private.pri_import_row_hmac(
        p_supermarket_id, 'products', v_payload
    );

    SELECT * INTO v_existing
      FROM public.csv_import_rows r
     WHERE r.import_id = p_import_id
       AND r.source_row_number = p_source_row_number;

    IF FOUND THEN
        IF v_existing.status = 'committed'
           AND v_existing.target_table = 'products'
           AND v_existing.row_fingerprint IS NOT DISTINCT FROM v_fingerprint THEN
            RETURN jsonb_build_object(
                'accepted', true, 'duplicate', true,
                'import_id', p_import_id,
                'source_row_number', p_source_row_number,
                'target_record_id', v_existing.target_record_id
            );
        END IF;
        RAISE EXCEPTION 'Import source row already has a non-committed outcome' USING ERRCODE = '55000';
    END IF;

    IF v_sku IS NOT NULL THEN
        PERFORM pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended(p_supermarket_id::text || ':' || lower(v_sku), 0)
        );
        IF EXISTS (
            SELECT 1 FROM public.products p
             WHERE p.supermarket_id = p_supermarket_id
               AND lower(btrim(p.sku)) = lower(v_sku)
        ) THEN
            RAISE EXCEPTION 'Product SKU already exists in this branch' USING ERRCODE = '23505';
        END IF;
    END IF;

    IF v_barcode IS NOT NULL THEN
        v_barcode_key := regexp_replace(lower(btrim(v_barcode)), '[[:space:]]+', '', 'g');
        IF v_barcode_key <> '' THEN
            PERFORM pg_catalog.pg_advisory_xact_lock(
                pg_catalog.hashtextextended(p_supermarket_id::text || ':barcode:' || v_barcode_key, 0)
            );
            IF EXISTS (
                SELECT 1 FROM public.products p
                 WHERE p.supermarket_id = p_supermarket_id
                   AND nullif(regexp_replace(lower(btrim(p.barcode)), '[[:space:]]+', '', 'g'), '') = v_barcode_key
            ) THEN
                RAISE EXCEPTION 'Product barcode already exists in this branch' USING ERRCODE = '23505';
            END IF;
        END IF;
    END IF;

    INSERT INTO public.products (
        supermarket_id, name, sku, barcode, brand, category, unit, is_active
    ) VALUES (
        p_supermarket_id, btrim(p_name), v_sku, v_barcode,
        nullif(btrim(p_brand), ''), nullif(btrim(p_category), ''),
        nullif(btrim(p_unit), ''), true
    ) RETURNING id INTO v_product_id;

    IF p_price IS NOT NULL THEN
        INSERT INTO public.price_history (supermarket_id, product_id, price, source)
        VALUES (p_supermarket_id, v_product_id, p_price, 'catalog_import')
        RETURNING id INTO v_price_id;
    END IF;

    IF p_stock_quantity IS NOT NULL THEN
        INSERT INTO public.inventory (supermarket_id, product_id, stock_quantity, minimum_stock)
        VALUES (p_supermarket_id, v_product_id, 0, 0)
        ON CONFLICT (supermarket_id, product_id) DO NOTHING;

        SELECT COALESCE(v.version, 0)
          INTO v_baseline_version
          FROM private.pri_inventory_state_versions v
         WHERE v.supermarket_id = p_supermarket_id
           AND v.product_id = v_product_id;
        v_baseline_version := COALESCE(v_baseline_version, 0);

        SELECT i.id, i.stock_quantity
          INTO v_inventory_id, v_stock_before
          FROM public.inventory i
         WHERE i.supermarket_id = p_supermarket_id
           AND i.product_id = v_product_id
         FOR UPDATE;

        IF v_inventory_id IS NULL THEN
            RAISE EXCEPTION 'Inventory row is not available for this product';
        END IF;

        v_delta := p_stock_quantity - v_stock_before;
        IF v_delta <> 0 THEN
            INSERT INTO public.inventory_movements (
                supermarket_id, product_id, movement_type, quantity_delta,
                reason, reference, created_by,
                csv_import_id, csv_source_row_number, idempotency_key
            ) VALUES (
                p_supermarket_id, v_product_id, 'adjustment', v_delta,
                'Ajuste de saldo mediante importación CSV',
                pg_catalog.format('CSV import %s row %s', p_import_id, p_source_row_number),
                v_actor,
                p_import_id, p_source_row_number,
                pg_catalog.format('csv-inventory:%s:%s', p_import_id, p_source_row_number)
            ) RETURNING id INTO v_movement_id;
        END IF;

        UPDATE public.inventory
           SET minimum_stock = v_minimum_stock,
               updated_at = pg_catalog.now()
         WHERE id = v_inventory_id;

        SELECT COALESCE(v.version, 0)
          INTO v_post_version
          FROM private.pri_inventory_state_versions v
         WHERE v.supermarket_id = p_supermarket_id
           AND v.product_id = v_product_id;
        v_post_version := COALESCE(v_post_version, v_baseline_version);
    END IF;

    IF p_stock_quantity IS NOT NULL THEN
    END IF;

    INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number,
        row_fingerprint, fingerprint_key_version,
        status, target_table, target_record_id, created_by,
        inventory_product_id, inventory_movement_id,
        inventory_baseline_version, inventory_post_version
    ) VALUES (
        p_import_id, p_supermarket_id, p_source_row_number,
        v_fingerprint, 1,
        'committed', 'products', v_product_id, v_actor,
        CASE WHEN p_stock_quantity IS NOT NULL THEN v_product_id END,
        CASE WHEN p_stock_quantity IS NOT NULL THEN v_movement_id END,
        CASE WHEN p_stock_quantity IS NOT NULL THEN v_baseline_version END,
        CASE WHEN p_stock_quantity IS NOT NULL THEN v_post_version END
    );

    RETURN jsonb_build_object(
        'accepted', true, 'duplicate', false,
        'import_id', p_import_id,
        'source_row_number', p_source_row_number,
        'target_record_id', v_product_id,
        'price_history_id', v_price_id,
        'inventory_id', v_inventory_id,
        'inventory_movement_id', v_movement_id
    );
END;
$$;

REVOKE ALL ON FUNCTION private.pri_import_product_catalog_row(
    bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.pri_import_product_catalog_row(
    bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric
) TO authenticated;

CREATE OR REPLACE FUNCTION public.pri_import_product_catalog_row(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_source_row_number integer,
    p_name text,
    p_sku text DEFAULT NULL,
    p_barcode text DEFAULT NULL,
    p_brand text DEFAULT NULL,
    p_category text DEFAULT NULL,
    p_unit text DEFAULT NULL,
    p_price numeric DEFAULT NULL,
    p_stock_quantity numeric DEFAULT NULL,
    p_minimum_stock numeric DEFAULT NULL
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $$
    SELECT private.pri_import_product_catalog_row(
        p_import_id, p_supermarket_id, p_source_row_number,
        p_name, p_sku, p_barcode, p_brand, p_category, p_unit,
        p_price, p_stock_quantity, p_minimum_stock
    );
$$;

REVOKE ALL ON FUNCTION public.pri_import_product_catalog_row(
    bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_import_product_catalog_row(
    bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric
) TO authenticated, service_role;

COMMENT ON FUNCTION public.pri_import_product_catalog_row(
    bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric
) IS 'Atomic unified product catalog import: product, optional sale price and optional stock snapshot in one transaction.';

COMMIT;
