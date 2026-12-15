-- PRI: atomic sale posting to the branch inventory movement ledger.
-- This is additive. Existing import RPCs remain unchanged until they are
-- migrated to the same posting contract in a follow-up migration.
--
-- A sale, its lines, and all negative inventory movements commit or roll back
-- together. The existing apply_inventory_movement() trigger remains the sole
-- writer of inventory.stock_quantity.

-- Reuse the inventory movement ledger for POS-originated movements while
-- keeping CSV row provenance strict and independently identifiable.
ALTER TABLE public.inventory_movements
    DROP CONSTRAINT IF EXISTS inventory_movements_csv_provenance_check;

ALTER TABLE public.inventory_movements
    ADD CONSTRAINT inventory_movements_csv_provenance_check CHECK (
        (
            csv_import_id IS NULL
            AND csv_source_row_number IS NULL
            AND (
                idempotency_key IS NULL
                OR (
                    movement_type = 'sale'
                    AND idempotency_key ~ '^sale:[0-9]+:[0-9]+(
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
AS $function$
DECLARE
    v_actor uuid := (SELECT auth.uid());
    v_sale_id bigint;
    v_existing public.sales%ROWTYPE;
    v_total numeric(14,2);
    v_item_count integer;
    v_expected_items jsonb;
    v_existing_items jsonb;
    v_item record;
    v_stock numeric;
    v_movement_count integer := 0;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'Authentication required' USING ERRCODE = '42501';
    END IF;

    IF p_supermarket_id IS NULL OR p_supermarket_id <= 0
       OR NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'sales.create')
       OR NOT private.has_permission(p_supermarket_id, 'inventory.update') THEN
        RAISE EXCEPTION 'Not authorized to post sales and inventory for this branch'
            USING ERRCODE = '42501';
    END IF;

    IF p_external_id IS NULL
       OR length(btrim(p_external_id)) = 0
       OR length(p_external_id) > 160
       OR p_sold_at IS NULL
       OR p_items IS NULL
       OR pg_catalog.jsonb_typeof(p_items) IS DISTINCT FROM 'array'
       OR pg_catalog.jsonb_array_length(p_items) = 0
       OR pg_catalog.jsonb_array_length(p_items) > 1000
       OR pg_catalog.octet_length(p_items::text) > 1048576 THEN
        RAISE EXCEPTION 'Invalid sale payload' USING ERRCODE = '22023';
    END IF;

    SELECT count(*) INTO v_item_count
    FROM pg_catalog.jsonb_to_recordset(p_items)
      AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    IF v_item_count <> pg_catalog.jsonb_array_length(p_items)
       OR EXISTS (
            SELECT 1
            FROM pg_catalog.jsonb_to_recordset(p_items)
              AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
            WHERE x.product_id IS NULL OR x.product_id <= 0
               OR x.quantity IS NULL
               OR x.quantity::text IN ('NaN', 'Infinity', '-Infinity')
               OR x.quantity <= 0 OR x.quantity > 999999999.999
               OR x.quantity <> round(x.quantity, 3)
               OR x.unit_price IS NULL
               OR x.unit_price::text IN ('NaN', 'Infinity', '-Infinity')
               OR x.unit_price < 0 OR x.unit_price > 999999999999.99
               OR x.unit_price <> round(x.unit_price, 2)
               OR coalesce(x.discount, 0)::text IN ('NaN', 'Infinity', '-Infinity')
               OR coalesce(x.discount, 0) < 0
               OR coalesce(x.discount, 0) > x.quantity * x.unit_price
               OR coalesce(x.discount, 0) <> round(coalesce(x.discount, 0), 2)
       ) THEN
        RAISE EXCEPTION 'Invalid sale item values' USING ERRCODE = '22023';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        WHERE coalesce(x.discount, 0) <> 0
    ) THEN
        RAISE EXCEPTION 'POS discounts are not enabled in this release'
            USING ERRCODE = '42501';
    END IF;

    -- Serialize retries of the same external ticket before checking/inserting.
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(
            p_supermarket_id::text || ':' || btrim(p_external_id), 0
        )
    );

    SELECT
        pg_catalog.jsonb_agg(
            pg_catalog.jsonb_build_object(
                'product_id', x.product_id,
                'quantity', x.quantity,
                'unit_price', x.unit_price,
                'discount', coalesce(x.discount, 0)
            )
            ORDER BY x.product_id, x.quantity, x.unit_price, coalesce(x.discount, 0)
        ),
        round(sum(x.quantity * x.unit_price - coalesce(x.discount, 0)), 2)::numeric(14,2)
    INTO v_expected_items, v_total
    FROM pg_catalog.jsonb_to_recordset(p_items)
      AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    SELECT s.* INTO v_existing
    FROM public.sales s
    WHERE s.supermarket_id = p_supermarket_id
      AND s.external_id = btrim(p_external_id)
    FOR UPDATE;

    IF FOUND THEN
        SELECT pg_catalog.jsonb_agg(
            pg_catalog.jsonb_build_object(
                'product_id', si.product_id,
                'quantity', si.quantity,
                'unit_price', si.unit_price,
                'discount', si.discount
            )
            ORDER BY si.product_id, si.quantity, si.unit_price, si.discount
        )
        INTO v_existing_items
        FROM public.sale_items si
        WHERE si.sale_id = v_existing.id
          AND si.supermarket_id = p_supermarket_id;

        IF v_existing.sold_at IS DISTINCT FROM p_sold_at
           OR v_existing.total_amount IS DISTINCT FROM v_total
           OR v_existing_items IS DISTINCT FROM v_expected_items THEN
            RAISE EXCEPTION 'External ticket already exists with different contents'
                USING ERRCODE = '23505';
        END IF;

        -- The legacy import path may have created this ticket without posting
        -- stock. Never silently report it as posted: verify a movement exists
        -- for every distinct product before returning duplicate=true.
        IF EXISTS (
            SELECT 1
            FROM (
                SELECT x.product_id
                FROM pg_catalog.jsonb_to_recordset(p_items)
                  AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
                GROUP BY x.product_id
            ) requested
            WHERE NOT EXISTS (
                SELECT 1
                FROM public.inventory_movements m
                WHERE m.supermarket_id = p_supermarket_id
                  AND m.idempotency_key =
                      'sale:' || v_existing.id::text || ':' || requested.product_id::text
                  AND m.product_id = requested.product_id
                  AND m.movement_type = 'sale'
                  AND m.reference = 'Sale ' || v_existing.id::text
                  AND m.quantity_delta = -(
                      SELECT sum(x.quantity)
                      FROM pg_catalog.jsonb_to_recordset(p_items)
                        AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
                      WHERE x.product_id = requested.product_id
                  )
            )
        ) THEN
            RAISE EXCEPTION 'Existing sale has no complete inventory posting; reconciliation required'
                USING ERRCODE = '55000';
        END IF;

        RETURN pg_catalog.jsonb_build_object(
            'sale_id', v_existing.id,
            'duplicate', true,
            'items_inserted', 0,
            'movements_inserted', 0,
            'total_amount', v_total
        );
    END IF;

    -- A replay of a previously committed ticket is resolved before checking
    -- mutable catalog state. A later price change or product deactivation must
    -- not turn a valid retry into a new/failed sale.
    IF EXISTS (
        SELECT 1
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        LEFT JOIN public.products p
          ON p.id = x.product_id AND p.supermarket_id = p_supermarket_id
        WHERE p.id IS NULL OR p.is_active IS DISTINCT FROM true
    ) THEN
        RAISE EXCEPTION 'One or more products are inactive or outside this branch'
            USING ERRCODE = '23503';
    END IF;

    -- For a new ticket, the latest branch price is authoritative.
    IF EXISTS (
        SELECT 1
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        LEFT JOIN LATERAL (
            SELECT ph.price
            FROM public.price_history ph
            WHERE ph.supermarket_id = p_supermarket_id
              AND ph.product_id = x.product_id
            ORDER BY ph.recorded_at DESC, ph.id DESC
            LIMIT 1
        ) latest ON true
        WHERE latest.price IS NULL OR x.unit_price IS DISTINCT FROM latest.price
    ) THEN
        RAISE EXCEPTION 'Sale price does not match the latest authorized branch price'
            USING ERRCODE = '23514';
    END IF;

    -- Ensure all balance rows exist before locking. Lock order is deterministic
    -- across overlapping multi-product sales, preventing deadlocks.
    INSERT INTO public.inventory (supermarket_id, product_id, stock_quantity, minimum_stock)
    SELECT p_supermarket_id, requested.product_id, 0, 0
    FROM (
        SELECT x.product_id
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        GROUP BY x.product_id
        ORDER BY x.product_id
    ) requested
    ON CONFLICT (supermarket_id, product_id) DO NOTHING;

    FOR v_item IN
        SELECT x.product_id, sum(x.quantity)::numeric(14,3) AS quantity
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        GROUP BY x.product_id
        ORDER BY x.product_id
    LOOP
        SELECT i.stock_quantity INTO v_stock
        FROM public.inventory i
        WHERE i.supermarket_id = p_supermarket_id
          AND i.product_id = v_item.product_id
        FOR UPDATE;

        IF v_stock IS NULL OR v_stock < v_item.quantity THEN
            RAISE EXCEPTION 'Insufficient stock for product % (available %, requested %)',
                v_item.product_id, coalesce(v_stock, 0), v_item.quantity
                USING ERRCODE = '23514';
        END IF;
    END LOOP;

    INSERT INTO public.sales (supermarket_id, external_id, sold_at, total_amount, source)
    VALUES (
        p_supermarket_id,
        btrim(p_external_id),
        p_sold_at,
        v_total,
        coalesce(nullif(btrim(p_source), ''), 'pos')
    )
    RETURNING id INTO v_sale_id;

    INSERT INTO public.sale_items
        (sale_id, product_id, quantity, unit_price, discount, supermarket_id)
    SELECT
        v_sale_id, x.product_id, x.quantity, x.unit_price,
        coalesce(x.discount, 0), p_supermarket_id
    FROM pg_catalog.jsonb_to_recordset(p_items)
      AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    FOR v_item IN
        SELECT x.product_id, sum(x.quantity)::numeric(14,3) AS quantity
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        GROUP BY x.product_id
        ORDER BY x.product_id
    LOOP
        INSERT INTO public.inventory_movements (
            supermarket_id, product_id, movement_type, quantity_delta,
            reason, reference, created_by, idempotency_key
        )
        VALUES (
            p_supermarket_id,
            v_item.product_id,
            'sale',
            -v_item.quantity,
            'Salida por venta confirmada',
            'Sale ' || v_sale_id::text,
            v_actor,
            'sale:' || v_sale_id::text || ':' || v_item.product_id::text
        );
        v_movement_count := v_movement_count + 1;
    END LOOP;

    RETURN pg_catalog.jsonb_build_object(
        'sale_id', v_sale_id,
        'duplicate', false,
        'items_inserted', v_item_count,
        'movements_inserted', v_movement_count,
        'total_amount', v_total
    );
END;
$function$;

REVOKE ALL ON FUNCTION public.pri_post_sale_with_inventory(
    bigint, text, timestamptz, text, jsonb
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_post_sale_with_inventory(
    bigint, text, timestamptz, text, jsonb
) TO authenticated;

COMMENT ON FUNCTION public.pri_post_sale_with_inventory(
    bigint, text, timestamptz, text, jsonb
) IS
'Posts a branch-scoped sale and its inventory deductions atomically. Requires sales.create and inventory.update; retries must match the original ticket payload.';

                )
            )
        )
        OR
        (
            csv_import_id IS NOT NULL
            AND csv_source_row_number IS NOT NULL
            AND csv_source_row_number >= 2
            AND csv_source_row_number <= 10001
            AND idempotency_key IS NOT NULL
            AND idempotency_key = format(
                'csv-inventory:%s:%s',
                csv_import_id,
                csv_source_row_number
            )
        )
    );

CREATE OR REPLACE FUNCTION public.pri_post_sale_with_inventory(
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
AS $function$
DECLARE
    v_actor uuid := (SELECT auth.uid());
    v_sale_id bigint;
    v_existing public.sales%ROWTYPE;
    v_total numeric(14,2);
    v_item_count integer;
    v_expected_items jsonb;
    v_existing_items jsonb;
    v_item record;
    v_stock numeric;
    v_movement_count integer := 0;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'Authentication required' USING ERRCODE = '42501';
    END IF;

    IF p_supermarket_id IS NULL OR p_supermarket_id <= 0
       OR NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'sales.create')
       OR NOT private.has_permission(p_supermarket_id, 'inventory.update') THEN
        RAISE EXCEPTION 'Not authorized to post sales and inventory for this branch'
            USING ERRCODE = '42501';
    END IF;

    IF p_external_id IS NULL
       OR length(btrim(p_external_id)) = 0
       OR length(p_external_id) > 160
       OR p_sold_at IS NULL
       OR p_items IS NULL
       OR pg_catalog.jsonb_typeof(p_items) IS DISTINCT FROM 'array'
       OR pg_catalog.jsonb_array_length(p_items) = 0
       OR pg_catalog.jsonb_array_length(p_items) > 1000
       OR pg_catalog.octet_length(p_items::text) > 1048576 THEN
        RAISE EXCEPTION 'Invalid sale payload' USING ERRCODE = '22023';
    END IF;

    SELECT count(*) INTO v_item_count
    FROM pg_catalog.jsonb_to_recordset(p_items)
      AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    IF v_item_count <> pg_catalog.jsonb_array_length(p_items)
       OR EXISTS (
            SELECT 1
            FROM pg_catalog.jsonb_to_recordset(p_items)
              AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
            WHERE x.product_id IS NULL OR x.product_id <= 0
               OR x.quantity IS NULL
               OR x.quantity::text IN ('NaN', 'Infinity', '-Infinity')
               OR x.quantity <= 0 OR x.quantity > 999999999.999
               OR x.quantity <> round(x.quantity, 3)
               OR x.unit_price IS NULL
               OR x.unit_price::text IN ('NaN', 'Infinity', '-Infinity')
               OR x.unit_price < 0 OR x.unit_price > 999999999999.99
               OR x.unit_price <> round(x.unit_price, 2)
               OR coalesce(x.discount, 0)::text IN ('NaN', 'Infinity', '-Infinity')
               OR coalesce(x.discount, 0) < 0
               OR coalesce(x.discount, 0) > x.quantity * x.unit_price
               OR coalesce(x.discount, 0) <> round(coalesce(x.discount, 0), 2)
       ) THEN
        RAISE EXCEPTION 'Invalid sale item values' USING ERRCODE = '22023';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        LEFT JOIN public.products p
          ON p.id = x.product_id AND p.supermarket_id = p_supermarket_id
        WHERE p.id IS NULL OR p.is_active IS DISTINCT FROM true
    ) THEN
        RAISE EXCEPTION 'One or more products are inactive or outside this branch'
            USING ERRCODE = '23503';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        WHERE coalesce(x.discount, 0) <> 0
    ) THEN
        RAISE EXCEPTION 'POS discounts are not enabled in this release'
            USING ERRCODE = '42501';
    END IF;

    -- The client cannot choose or override a selling price. The latest price
    -- recorded for this exact branch/product pair is authoritative.
    IF EXISTS (
        SELECT 1
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        LEFT JOIN LATERAL (
            SELECT ph.price
            FROM public.price_history ph
            WHERE ph.supermarket_id = p_supermarket_id
              AND ph.product_id = x.product_id
            ORDER BY ph.recorded_at DESC, ph.id DESC
            LIMIT 1
        ) latest ON true
        WHERE latest.price IS NULL OR x.unit_price IS DISTINCT FROM latest.price
    ) THEN
        RAISE EXCEPTION 'Sale price does not match the latest authorized branch price'
            USING ERRCODE = '23514';
    END IF;

    -- Serialize retries of the same external ticket before checking/inserting.
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(
            p_supermarket_id::text || ':' || btrim(p_external_id), 0
        )
    );

    SELECT
        pg_catalog.jsonb_agg(
            pg_catalog.jsonb_build_object(
                'product_id', x.product_id,
                'quantity', x.quantity,
                'unit_price', x.unit_price,
                'discount', coalesce(x.discount, 0)
            )
            ORDER BY x.product_id, x.quantity, x.unit_price, coalesce(x.discount, 0)
        ),
        round(sum(x.quantity * x.unit_price - coalesce(x.discount, 0)), 2)::numeric(14,2)
    INTO v_expected_items, v_total
    FROM pg_catalog.jsonb_to_recordset(p_items)
      AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    SELECT s.* INTO v_existing
    FROM public.sales s
    WHERE s.supermarket_id = p_supermarket_id
      AND s.external_id = btrim(p_external_id)
    FOR UPDATE;

    IF FOUND THEN
        SELECT pg_catalog.jsonb_agg(
            pg_catalog.jsonb_build_object(
                'product_id', si.product_id,
                'quantity', si.quantity,
                'unit_price', si.unit_price,
                'discount', si.discount
            )
            ORDER BY si.product_id, si.quantity, si.unit_price, si.discount
        )
        INTO v_existing_items
        FROM public.sale_items si
        WHERE si.sale_id = v_existing.id
          AND si.supermarket_id = p_supermarket_id;

        IF v_existing.sold_at IS DISTINCT FROM p_sold_at
           OR v_existing.total_amount IS DISTINCT FROM v_total
           OR v_existing_items IS DISTINCT FROM v_expected_items THEN
            RAISE EXCEPTION 'External ticket already exists with different contents'
                USING ERRCODE = '23505';
        END IF;

        -- The legacy import path may have created this ticket without posting
        -- stock. Never silently report it as posted: verify a movement exists
        -- for every distinct product before returning duplicate=true.
        IF EXISTS (
            SELECT 1
            FROM (
                SELECT x.product_id
                FROM pg_catalog.jsonb_to_recordset(p_items)
                  AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
                GROUP BY x.product_id
            ) requested
            WHERE NOT EXISTS (
                SELECT 1
                FROM public.inventory_movements m
                WHERE m.supermarket_id = p_supermarket_id
                  AND m.idempotency_key =
                      'sale:' || v_existing.id::text || ':' || requested.product_id::text
                  AND m.product_id = requested.product_id
                  AND m.movement_type = 'sale'
                  AND m.reference = 'Sale ' || v_existing.id::text
                  AND m.quantity_delta = -(
                      SELECT sum(x.quantity)
                      FROM pg_catalog.jsonb_to_recordset(p_items)
                        AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
                      WHERE x.product_id = requested.product_id
                  )
            )
        ) THEN
            RAISE EXCEPTION 'Existing sale has no complete inventory posting; reconciliation required'
                USING ERRCODE = '55000';
        END IF;

        RETURN pg_catalog.jsonb_build_object(
            'sale_id', v_existing.id,
            'duplicate', true,
            'items_inserted', 0,
            'movements_inserted', 0,
            'total_amount', v_total
        );
    END IF;

    -- Ensure all balance rows exist before locking. Lock order is deterministic
    -- across overlapping multi-product sales, preventing deadlocks.
    INSERT INTO public.inventory (supermarket_id, product_id, stock_quantity, minimum_stock)
    SELECT p_supermarket_id, requested.product_id, 0, 0
    FROM (
        SELECT x.product_id
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        GROUP BY x.product_id
        ORDER BY x.product_id
    ) requested
    ON CONFLICT (supermarket_id, product_id) DO NOTHING;

    FOR v_item IN
        SELECT x.product_id, sum(x.quantity)::numeric(14,3) AS quantity
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        GROUP BY x.product_id
        ORDER BY x.product_id
    LOOP
        SELECT i.stock_quantity INTO v_stock
        FROM public.inventory i
        WHERE i.supermarket_id = p_supermarket_id
          AND i.product_id = v_item.product_id
        FOR UPDATE;

        IF v_stock IS NULL OR v_stock < v_item.quantity THEN
            RAISE EXCEPTION 'Insufficient stock for product % (available %, requested %)',
                v_item.product_id, coalesce(v_stock, 0), v_item.quantity
                USING ERRCODE = '23514';
        END IF;
    END LOOP;

    INSERT INTO public.sales (supermarket_id, external_id, sold_at, total_amount, source)
    VALUES (
        p_supermarket_id,
        btrim(p_external_id),
        p_sold_at,
        v_total,
        coalesce(nullif(btrim(p_source), ''), 'pos')
    )
    RETURNING id INTO v_sale_id;

    INSERT INTO public.sale_items
        (sale_id, product_id, quantity, unit_price, discount, supermarket_id)
    SELECT
        v_sale_id, x.product_id, x.quantity, x.unit_price,
        coalesce(x.discount, 0), p_supermarket_id
    FROM pg_catalog.jsonb_to_recordset(p_items)
      AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    FOR v_item IN
        SELECT x.product_id, sum(x.quantity)::numeric(14,3) AS quantity
        FROM pg_catalog.jsonb_to_recordset(p_items)
          AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        GROUP BY x.product_id
        ORDER BY x.product_id
    LOOP
        INSERT INTO public.inventory_movements (
            supermarket_id, product_id, movement_type, quantity_delta,
            reason, reference, created_by, idempotency_key
        )
        VALUES (
            p_supermarket_id,
            v_item.product_id,
            'sale',
            -v_item.quantity,
            'Salida por venta confirmada',
            'Sale ' || v_sale_id::text,
            v_actor,
            'sale:' || v_sale_id::text || ':' || v_item.product_id::text
        );
        v_movement_count := v_movement_count + 1;
    END LOOP;

    RETURN pg_catalog.jsonb_build_object(
        'sale_id', v_sale_id,
        'duplicate', false,
        'items_inserted', v_item_count,
        'movements_inserted', v_movement_count,
        'total_amount', v_total
    );
END;
$function$;

REVOKE ALL ON FUNCTION public.pri_post_sale_with_inventory(
    bigint, text, timestamptz, text, jsonb
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_post_sale_with_inventory(
    bigint, text, timestamptz, text, jsonb
) TO authenticated;

COMMENT ON FUNCTION public.pri_post_sale_with_inventory(
    bigint, text, timestamptz, text, jsonb
) IS
'Posts a branch-scoped sale and its inventory deductions atomically. Requires sales.create and inventory.update; retries must match the original ticket payload.';
