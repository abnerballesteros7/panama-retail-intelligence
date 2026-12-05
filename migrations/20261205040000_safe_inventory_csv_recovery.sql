BEGIN;

ALTER TABLE public.inventory_movements
    ADD COLUMN IF NOT EXISTS csv_import_id bigint,
    ADD COLUMN IF NOT EXISTS csv_source_row_number integer,
    ADD COLUMN IF NOT EXISTS idempotency_key text;

ALTER TABLE public.inventory_movements
    ADD CONSTRAINT inventory_movements_csv_provenance_check
    CHECK (
        (
            csv_import_id IS NULL
            AND csv_source_row_number IS NULL
            AND idempotency_key IS NULL
        )
        OR (
            csv_import_id IS NOT NULL
            AND csv_source_row_number BETWEEN 2 AND 10001
            AND idempotency_key IS NOT NULL
            AND idempotency_key = pg_catalog.format(
                'csv-inventory:%s:%s', csv_import_id, csv_source_row_number
            )
        )
    );

ALTER TABLE public.inventory_movements
    ADD CONSTRAINT inventory_movements_csv_import_fk
    FOREIGN KEY (csv_import_id, supermarket_id)
    REFERENCES public.csv_imports (id, supermarket_id)
    ON DELETE RESTRICT;

CREATE UNIQUE INDEX inventory_movements_import_idempotency_key
    ON public.inventory_movements (supermarket_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

-- Authenticated users may create manual movements, but CSV provenance must
-- only be attached by the private atomic import RPC.
CREATE POLICY inventory_movements_csv_provenance_rpc_only
    ON public.inventory_movements
    AS RESTRICTIVE
    FOR INSERT
    TO authenticated
    WITH CHECK (
        csv_import_id IS NULL
        AND csv_source_row_number IS NULL
        AND idempotency_key IS NULL
    );

ALTER TABLE public.csv_import_rows
    ADD COLUMN IF NOT EXISTS inventory_product_id bigint,
    ADD COLUMN IF NOT EXISTS inventory_movement_id bigint,
    ADD COLUMN IF NOT EXISTS inventory_baseline_version bigint,
    ADD COLUMN IF NOT EXISTS inventory_post_version bigint;

ALTER TABLE public.csv_import_rows
    ADD CONSTRAINT csv_import_rows_inventory_movement_fk
    FOREIGN KEY (inventory_movement_id)
    REFERENCES public.inventory_movements (id)
    ON DELETE RESTRICT;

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
            target_table = 'inventory'
            AND status = 'committed'
            AND inventory_product_id IS NOT NULL
            AND inventory_baseline_version IS NOT NULL
            AND inventory_post_version IS NOT NULL
            AND inventory_baseline_version >= 0
            AND inventory_post_version >= inventory_baseline_version
            AND (inventory_movement_id IS NULL OR inventory_movement_id > 0)
        )
    );

CREATE TABLE private.pri_csv_import_inventory_baselines (
    import_id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    product_id bigint NOT NULL,
    inventory_id bigint NOT NULL,
    baseline_version bigint NOT NULL CHECK (baseline_version >= 0),
    baseline_stock_quantity numeric NOT NULL CHECK (baseline_stock_quantity >= 0),
    baseline_minimum_stock numeric NOT NULL CHECK (baseline_minimum_stock >= 0),
    captured_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
    PRIMARY KEY (import_id, supermarket_id, product_id)
);

REVOKE ALL ON TABLE private.pri_csv_import_inventory_baselines
    FROM PUBLIC, anon, authenticated, service_role;

CREATE OR REPLACE FUNCTION private.pri_capture_csv_inventory_baseline(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_product_ids bigint[]
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_actor uuid := auth.uid();
    v_import public.csv_imports%ROWTYPE;
    v_requested integer;
    v_distinct integer;
    v_captured integer;
BEGIN
    IF v_actor IS NULL
       OR p_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_product_ids IS NULL
       OR cardinality(p_product_ids) > 10000
       OR array_position(p_product_ids, NULL) IS NOT NULL
       OR EXISTS (SELECT 1 FROM unnest(p_product_ids) AS x WHERE x <= 0) THEN
        RAISE EXCEPTION 'Invalid inventory baseline request' USING ERRCODE = '22023';
    END IF;

    SELECT count(*), count(DISTINCT x)
      INTO v_requested, v_distinct
      FROM unnest(p_product_ids) AS x;

    IF v_requested <> v_distinct THEN
        RAISE EXCEPTION 'Inventory baseline product IDs must be unique'
            USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.create')
       OR NOT private.has_permission(p_supermarket_id, 'inventory.update') THEN
        RAISE EXCEPTION 'Not authorized to capture inventory baseline'
            USING ERRCODE = '42501';
    END IF;

    SELECT i.* INTO v_import
      FROM public.csv_imports i
     WHERE i.id = p_import_id
       AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_import.import_type <> 'inventory'
       OR v_import.status <> 'processing'
       OR v_import.uploaded_by IS DISTINCT FROM v_actor THEN
        RAISE EXCEPTION 'Inventory import is not eligible for baseline capture'
            USING ERRCODE = '42501';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM unnest(p_product_ids) AS requested(product_id)
         WHERE NOT EXISTS (
             SELECT 1 FROM public.products p
              WHERE p.id = requested.product_id
                AND p.supermarket_id = p_supermarket_id
         )
    ) THEN
        RAISE EXCEPTION 'Baseline contains a product outside the import branch'
            USING ERRCODE = '23503';
    END IF;

    -- Create missing inventory rows in stable key order, then lock all rows
    -- in that same order before recording their post-creation baseline version.
    INSERT INTO public.inventory (
        supermarket_id, product_id, stock_quantity, minimum_stock
    )
    SELECT p_supermarket_id, requested.product_id, 0, 0
      FROM unnest(p_product_ids) AS requested(product_id)
     ORDER BY requested.product_id
    ON CONFLICT (supermarket_id, product_id) DO NOTHING;

    PERFORM i.id
      FROM public.inventory i
      JOIN unnest(p_product_ids) AS requested(product_id)
        ON requested.product_id = i.product_id
     WHERE i.supermarket_id = p_supermarket_id
     ORDER BY i.product_id
     FOR UPDATE OF i;

    INSERT INTO private.pri_csv_import_inventory_baselines (
        import_id, supermarket_id, product_id, inventory_id,
        baseline_version, baseline_stock_quantity, baseline_minimum_stock
    )
    SELECT p_import_id, p_supermarket_id, i.product_id, i.id,
           COALESCE(v.version, 0), i.stock_quantity, i.minimum_stock
      FROM public.inventory i
      JOIN unnest(p_product_ids) AS requested(product_id)
        ON requested.product_id = i.product_id
      LEFT JOIN private.pri_inventory_state_versions v
        ON v.supermarket_id = i.supermarket_id
       AND v.product_id = i.product_id
     WHERE i.supermarket_id = p_supermarket_id
    ON CONFLICT (import_id, supermarket_id, product_id) DO NOTHING;

    SELECT count(*)
      INTO v_captured
      FROM private.pri_csv_import_inventory_baselines b
     WHERE b.import_id = p_import_id
       AND b.supermarket_id = p_supermarket_id
       AND b.product_id = ANY(p_product_ids);

    IF v_captured <> v_requested THEN
        RAISE EXCEPTION 'Inventory baseline is incomplete'
            USING ERRCODE = '55000';
    END IF;

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'captured_count', v_captured
    );
END;
$function$;

CREATE OR REPLACE FUNCTION public.pri_capture_csv_inventory_baseline(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_product_ids bigint[]
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_capture_csv_inventory_baseline(
        p_import_id, p_supermarket_id, p_product_ids
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_capture_csv_inventory_baseline(bigint,bigint,bigint[])
    FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION public.pri_capture_csv_inventory_baseline(bigint,bigint,bigint[])
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION private.pri_capture_csv_inventory_baseline(bigint,bigint,bigint[])
    TO authenticated;
GRANT EXECUTE ON FUNCTION public.pri_capture_csv_inventory_baseline(bigint,bigint,bigint[])
    TO authenticated;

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
AS $function$
DECLARE
    v_actor uuid := auth.uid();
    v_import public.csv_imports%ROWTYPE;
    v_existing public.csv_import_rows%ROWTYPE;
    v_baseline private.pri_csv_import_inventory_baselines%ROWTYPE;
    v_inventory_id bigint;
    v_stock_before numeric;
    v_delta numeric;
    v_movement_id bigint;
    v_current_version bigint;
    v_post_version bigint;
    v_expected_fingerprint text;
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

    SELECT * INTO v_import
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

    SELECT * INTO v_existing
      FROM public.csv_import_rows r
     WHERE r.import_id = p_import_id
       AND r.source_row_number = p_source_row_number;

    IF FOUND THEN
        v_expected_fingerprint := private.pri_import_row_hmac(
            p_supermarket_id,
            'inventory',
            pg_catalog.jsonb_build_object(
                'product_id', p_product_id,
                'stock_quantity', p_stock_quantity::numeric(14,3),
                'minimum_stock', p_minimum_stock::numeric(14,3)
            )
        );
        IF v_existing.status = 'committed'
           AND v_existing.target_table = 'inventory'
           AND v_existing.inventory_product_id = p_product_id
           AND v_existing.row_fingerprint IS NOT DISTINCT FROM v_expected_fingerprint
           AND v_existing.inventory_baseline_version IS NOT NULL
           AND v_existing.inventory_post_version IS NOT NULL THEN
            RETURN pg_catalog.jsonb_build_object(
                'accepted', true, 'duplicate', true,
                'import_id', p_import_id,
                'source_row_number', p_source_row_number,
                'target_record_id', v_existing.target_record_id,
                'movement_id', v_existing.inventory_movement_id,
                'baseline_version', v_existing.inventory_baseline_version,
                'post_version', v_existing.inventory_post_version
            );
        END IF;
        RAISE EXCEPTION 'Import source row already has a non-committed outcome'
            USING ERRCODE = '55000';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.products p
         WHERE p.id = p_product_id
           AND p.supermarket_id = p_supermarket_id
    ) THEN
        RAISE EXCEPTION 'Product does not belong to the import branch'
            USING ERRCODE = '23503';
    END IF;

    SELECT * INTO v_baseline
      FROM private.pri_csv_import_inventory_baselines b
     WHERE b.import_id = p_import_id
       AND b.supermarket_id = p_supermarket_id
       AND b.product_id = p_product_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Inventory baseline is missing; replay is blocked'
            USING ERRCODE = '55000';
    END IF;

    SELECT i.id, i.stock_quantity
      INTO v_inventory_id, v_stock_before
      FROM public.inventory i
     WHERE i.supermarket_id = p_supermarket_id
       AND i.product_id = p_product_id
     FOR UPDATE;

    IF v_inventory_id IS NULL OR v_inventory_id <> v_baseline.inventory_id THEN
        RAISE EXCEPTION 'Inventory row changed or was recreated after baseline'
            USING ERRCODE = '55000';
    END IF;

    SELECT COALESCE(v.version, 0)
      INTO v_current_version
      FROM private.pri_inventory_state_versions v
     WHERE v.supermarket_id = p_supermarket_id
       AND v.product_id = p_product_id;

    v_current_version := COALESCE(v_current_version, 0);
    IF v_current_version <> v_baseline.baseline_version THEN
        RAISE EXCEPTION 'Inventory changed after baseline; snapshot replay is blocked'
            USING ERRCODE = '55000';
    END IF;

    v_delta := p_stock_quantity - v_stock_before;
    IF v_delta <> 0 THEN
        INSERT INTO public.inventory_movements (
            supermarket_id, product_id, movement_type, quantity_delta,
            reason, reference, created_by,
            csv_import_id, csv_source_row_number, idempotency_key
        )
        VALUES (
            p_supermarket_id, p_product_id, 'adjustment', v_delta,
            'Ajuste de saldo mediante importación CSV',
            pg_catalog.format('CSV import %s row %s', p_import_id, p_source_row_number),
            v_actor,
            p_import_id, p_source_row_number,
            pg_catalog.format('csv-inventory:%s:%s', p_import_id, p_source_row_number)
        )
        RETURNING id INTO v_movement_id;
    END IF;

    UPDATE public.inventory
       SET minimum_stock = p_minimum_stock,
           updated_at = pg_catalog.now()
     WHERE id = v_inventory_id;

    SELECT COALESCE(v.version, 0)
      INTO v_post_version
      FROM private.pri_inventory_state_versions v
     WHERE v.supermarket_id = p_supermarket_id
       AND v.product_id = p_product_id;
    v_post_version := COALESCE(v_post_version, 0);

    INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number,
        status, target_table, target_record_id, created_by,
        inventory_product_id, inventory_movement_id,
        inventory_baseline_version, inventory_post_version
    )
    VALUES (
        p_import_id, p_supermarket_id, p_source_row_number,
        'committed', 'inventory', v_inventory_id, v_actor,
        p_product_id, v_movement_id,
        v_baseline.baseline_version, v_post_version
    );

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true, 'duplicate', false,
        'import_id', p_import_id,
        'source_row_number', p_source_row_number,
        'target_record_id', v_inventory_id,
        'movement_id', v_movement_id,
        'baseline_version', v_baseline.baseline_version,
        'post_version', v_post_version,
        'stock_before', v_stock_before,
        'stock_after', p_stock_quantity
    );
END;
$function$;

REVOKE ALL ON FUNCTION private.pri_import_inventory_snapshot(bigint,bigint,bigint,numeric,numeric,integer)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION private.pri_import_inventory_snapshot(bigint,bigint,bigint,numeric,numeric,integer)
    TO authenticated;

-- Preserve the generic matcher for non-inventory imports. Inventory uses a
-- dedicated path that checks exact post-write/baseline versions under row locks.
ALTER FUNCTION private.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)
    RENAME TO pri_match_csv_import_recovery_rows_non_inventory;

CREATE OR REPLACE FUNCTION private.pri_match_inventory_recovery_rows(
    p_recovery_import_id bigint,
    p_supermarket_id bigint,
    p_candidates jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_actor uuid := auth.uid();
    v_attempt public.csv_import_recovery_attempts%ROWTYPE;
    v_original public.csv_imports%ROWTYPE;
    v_recovery public.csv_imports%ROWTYPE;
    v_item jsonb;
    v_payload jsonb;
    v_source_rows integer[];
    v_seen_rows integer[] := ARRAY[]::integer[];
    v_seen_products bigint[] := ARRAY[]::bigint[];
    v_matched_rows integer[] := ARRAY[]::integer[];
    v_replay_rows integer[] := ARRAY[]::integer[];
    v_fingerprint text;
    v_occurrence integer;
    v_occurrences jsonb := '{}'::jsonb;
    v_product_id bigint;
    v_match_count integer;
    v_original_row public.csv_import_rows%ROWTYPE;
    v_child_row public.csv_import_rows%ROWTYPE;
    v_baseline private.pri_csv_import_inventory_baselines%ROWTYPE;
    v_inventory_id bigint;
    v_current_stock numeric;
    v_current_version bigint;
    v_total_rows integer := 0;
BEGIN
    IF v_actor IS NULL
       OR p_recovery_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_candidates IS NULL
       OR pg_catalog.jsonb_typeof(p_candidates) IS DISTINCT FROM 'array'
       OR pg_catalog.jsonb_array_length(p_candidates) > 10000
       OR pg_catalog.octet_length(p_candidates::text) > 10485760 THEN
        RAISE EXCEPTION 'Invalid inventory recovery matching request'
            USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.read')
       OR NOT private.has_permission(p_supermarket_id, 'imports.create')
       OR NOT private.has_permission(p_supermarket_id, 'inventory.update') THEN
        RAISE EXCEPTION 'Not authorized to match inventory recovery rows'
            USING ERRCODE = '42501';
    END IF;

    SELECT a.* INTO v_attempt
      FROM public.csv_import_recovery_attempts a
     WHERE a.recovery_import_id = p_recovery_import_id
       AND a.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_attempt.created_by IS DISTINCT FROM v_actor
       OR v_attempt.status NOT IN ('claimed', 'processing') THEN
        RAISE EXCEPTION 'Inventory recovery attempt is not available'
            USING ERRCODE = '55000';
    END IF;

    SELECT i.* INTO v_original
      FROM public.csv_imports i
     WHERE i.id = v_attempt.original_import_id
       AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    SELECT i.* INTO v_recovery
      FROM public.csv_imports i
     WHERE i.id = p_recovery_import_id
       AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF v_original.id IS NULL OR v_recovery.id IS NULL
       OR v_original.uploaded_by IS DISTINCT FROM v_actor
       OR v_recovery.uploaded_by IS DISTINCT FROM v_actor
       OR v_original.import_type <> 'inventory'
       OR v_recovery.import_type <> 'inventory'
       OR v_original.status NOT IN ('partial', 'failed')
       OR v_recovery.status NOT IN ('pending', 'processing') THEN
        RAISE EXCEPTION 'Inventory imports are not eligible for recovery'
            USING ERRCODE = '55000';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.csv_import_rows r
         WHERE r.import_id = v_original.id
           AND r.supermarket_id = p_supermarket_id
           AND r.status = 'committed'
           AND (
               r.target_table <> 'inventory'
               OR r.inventory_product_id IS NULL
               OR r.inventory_baseline_version IS NULL
               OR r.inventory_post_version IS NULL
               OR r.fingerprint_key_version IS DISTINCT FROM 1
           )
    ) THEN
        RAISE EXCEPTION 'Original inventory import lacks complete version provenance'
            USING ERRCODE = '55000';
    END IF;

    FOR v_item IN SELECT value FROM pg_catalog.jsonb_array_elements(p_candidates)
    LOOP
        IF pg_catalog.jsonb_typeof(v_item) IS DISTINCT FROM 'object'
           OR (v_item - ARRAY['source_row_numbers', 'payload']::text[]) <> '{}'::jsonb
           OR pg_catalog.jsonb_typeof(v_item->'source_row_numbers') IS DISTINCT FROM 'array'
           OR pg_catalog.jsonb_array_length(v_item->'source_row_numbers') <> 1
           OR pg_catalog.jsonb_typeof(v_item->'payload') IS DISTINCT FROM 'object'
           OR (v_item->'payload' - ARRAY['product_id','stock_quantity','minimum_stock']::text[]) <> '{}'::jsonb
           OR NOT (v_item->'payload' ? 'product_id')
           OR NOT (v_item->'payload' ? 'stock_quantity')
           OR NOT (v_item->'payload' ? 'minimum_stock') THEN
            RAISE EXCEPTION 'Invalid inventory recovery candidate'
                USING ERRCODE = '22023';
        END IF;

        SELECT array_agg(value::integer ORDER BY ordinality)
          INTO v_source_rows
          FROM pg_catalog.jsonb_array_elements_text(v_item->'source_row_numbers')
               WITH ORDINALITY AS src(value, ordinality);

        IF v_source_rows IS NULL
           OR array_position(v_source_rows, NULL) IS NOT NULL
           OR v_source_rows[1] < 2 OR v_source_rows[1] > 10001
           OR v_source_rows[1] = ANY(v_seen_rows) THEN
            RAISE EXCEPTION 'Invalid or repeated inventory source row'
                USING ERRCODE = '22023';
        END IF;
        v_seen_rows := v_seen_rows || v_source_rows;
        v_total_rows := v_total_rows + 1;
        IF v_total_rows > 10000 THEN
            RAISE EXCEPTION 'Inventory recovery batch exceeds row limit'
                USING ERRCODE = '22023';
        END IF;

        v_product_id := (v_item->'payload'->>'product_id')::bigint;
        IF v_product_id IS NULL OR v_product_id <= 0
           OR v_product_id = ANY(v_seen_products)
           OR NOT EXISTS (
                SELECT 1 FROM public.products p
                 WHERE p.id = v_product_id
                   AND p.supermarket_id = p_supermarket_id
           ) THEN
            RAISE EXCEPTION 'Inventory candidate product is duplicated or outside branch'
                USING ERRCODE = '23503';
        END IF;
        v_seen_products := v_seen_products || v_product_id;

        -- Numeric parsing and domain limits are checked before HMAC. The atomic
        -- writer repeats these checks; this matcher never trusts client values.
        IF (v_item->'payload'->>'stock_quantity')::numeric < 0
           OR (v_item->'payload'->>'minimum_stock')::numeric < 0 THEN
            RAISE EXCEPTION 'Invalid inventory candidate quantities'
                USING ERRCODE = '22023';
        END IF;

        IF pg_catalog.jsonb_typeof(v_item->'payload'->'stock_quantity') IS DISTINCT FROM 'number'
           OR pg_catalog.jsonb_typeof(v_item->'payload'->'minimum_stock') IS DISTINCT FROM 'number'
           OR (v_item->'payload'->>'stock_quantity')::numeric < 0
           OR (v_item->'payload'->>'minimum_stock')::numeric < 0
           OR (v_item->'payload'->>'stock_quantity')::numeric > 99999999999.999
           OR (v_item->'payload'->>'minimum_stock')::numeric > 99999999999.999 THEN
            RAISE EXCEPTION 'Invalid inventory candidate quantities'
                USING ERRCODE = '22023';
        END IF;

        -- Canonicalize to the destination column scale before HMAC. JSONB
        -- numbers retain decimal scale, so 10 and 10.000 must hash identically
        -- to the numeric(14,3) inventory columns.
        v_payload := pg_catalog.jsonb_build_object(
            'product_id', v_product_id,
            'stock_quantity', (v_item->'payload'->>'stock_quantity')::numeric(14,3),
            'minimum_stock', (v_item->'payload'->>'minimum_stock')::numeric(14,3)
        );
        v_fingerprint := private.pri_import_row_hmac(
            p_supermarket_id, 'inventory', v_payload
        );
        v_occurrence := COALESCE((v_occurrences->>v_fingerprint)::integer, 0) + 1;
        v_occurrences := pg_catalog.jsonb_set(
            v_occurrences, ARRAY[v_fingerprint], pg_catalog.to_jsonb(v_occurrence), true
        );

        SELECT * INTO v_child_row
          FROM public.csv_import_rows r
         WHERE r.import_id = p_recovery_import_id
           AND r.supermarket_id = p_supermarket_id
           AND r.source_row_number = v_source_rows[1];

        IF FOUND THEN
            IF v_child_row.status <> 'committed'
               OR v_child_row.target_table <> 'inventory'
               OR v_child_row.row_fingerprint IS DISTINCT FROM v_fingerprint
               OR v_child_row.inventory_product_id IS DISTINCT FROM v_product_id
               OR v_child_row.inventory_post_version IS NULL THEN
                RAISE EXCEPTION 'Existing recovery row has conflicting inventory evidence'
                    USING ERRCODE = '55000';
            END IF;
            SELECT i.id, i.stock_quantity
              INTO v_inventory_id, v_current_stock
              FROM public.inventory i
             WHERE i.supermarket_id = p_supermarket_id
               AND i.product_id = v_product_id
             FOR UPDATE;
            SELECT COALESCE(v.version, 0) INTO v_current_version
              FROM private.pri_inventory_state_versions v
             WHERE v.supermarket_id = p_supermarket_id
               AND v.product_id = v_product_id;
            v_current_version := COALESCE(v_current_version, 0);
            SELECT * INTO v_baseline
              FROM private.pri_csv_import_inventory_baselines b
             WHERE b.import_id = p_recovery_import_id
               AND b.supermarket_id = p_supermarket_id
               AND b.product_id = v_product_id;
            IF v_inventory_id IS DISTINCT FROM v_child_row.target_record_id
               OR v_current_version <> v_child_row.inventory_post_version
               OR NOT FOUND
               OR v_baseline.baseline_version <> v_child_row.inventory_baseline_version THEN
                RAISE EXCEPTION 'Inventory changed after the recovery row was committed'
                    USING ERRCODE = '55000';
            END IF;
            IF v_child_row.inventory_movement_id IS NULL THEN
                IF v_current_stock IS DISTINCT FROM v_baseline.baseline_stock_quantity THEN
                    RAISE EXCEPTION 'Delta-zero recovery movement evidence is inconsistent'
                        USING ERRCODE = '55000';
                END IF;
            ELSIF NOT EXISTS (
                SELECT 1
                  FROM public.inventory_movements m
                 WHERE m.id = v_child_row.inventory_movement_id
                   AND m.supermarket_id = p_supermarket_id
                   AND m.product_id = v_product_id
                   AND m.movement_type = 'adjustment'
                   AND m.quantity_delta = v_current_stock - v_baseline.baseline_stock_quantity
                   AND m.csv_import_id IN (v_attempt.original_import_id, p_recovery_import_id)
                   AND m.csv_source_row_number BETWEEN 2 AND 10001
                   AND m.idempotency_key = pg_catalog.format(
                       'csv-inventory:%s:%s', m.csv_import_id, m.csv_source_row_number
                   )
                   AND m.reason = 'Ajuste de saldo mediante importación CSV'
                   AND m.created_by = v_child_row.created_by
            ) THEN
                RAISE EXCEPTION 'Committed recovery movement evidence is missing or inconsistent'
                    USING ERRCODE = '55000';
            END IF;
            v_matched_rows := v_matched_rows || v_source_rows;
            CONTINUE;
        END IF;

        SELECT count(*) INTO v_match_count
          FROM public.csv_import_rows r
         WHERE r.import_id = v_original.id
           AND r.supermarket_id = p_supermarket_id
           AND r.status = 'committed'
           AND r.row_fingerprint = v_fingerprint
           AND r.fingerprint_key_version = 1
           AND r.fingerprint_occurrence = v_occurrence;

        SELECT i.id, i.stock_quantity
          INTO v_inventory_id, v_current_stock
          FROM public.inventory i
         WHERE i.supermarket_id = p_supermarket_id
           AND i.product_id = v_product_id
         FOR UPDATE;

        SELECT COALESCE(v.version, 0) INTO v_current_version
          FROM private.pri_inventory_state_versions v
         WHERE v.supermarket_id = p_supermarket_id
           AND v.product_id = v_product_id;
        v_current_version := COALESCE(v_current_version, 0);

        IF v_match_count = 1 THEN
            SELECT r.* INTO v_original_row
              FROM public.csv_import_rows r
             WHERE r.import_id = v_original.id
               AND r.supermarket_id = p_supermarket_id
               AND r.status = 'committed'
               AND r.row_fingerprint = v_fingerprint
               AND r.fingerprint_key_version = 1
               AND r.fingerprint_occurrence = v_occurrence
             FOR UPDATE;

            IF v_original_row.target_table <> 'inventory'
               OR v_original_row.inventory_product_id <> v_product_id
               OR v_original_row.inventory_post_version IS NULL
               OR v_original_row.inventory_baseline_version IS NULL
               OR v_original_row.target_record_id IS DISTINCT FROM v_inventory_id
               OR v_current_version <> v_original_row.inventory_post_version THEN
                RAISE EXCEPTION 'Inventory changed after original import; matching is blocked'
                    USING ERRCODE = '55000';
            END IF;

            SELECT * INTO v_baseline
              FROM private.pri_csv_import_inventory_baselines b
             WHERE b.import_id = v_original.id
               AND b.supermarket_id = p_supermarket_id
               AND b.product_id = v_product_id;
            IF NOT FOUND
               OR v_baseline.inventory_id <> v_inventory_id
               OR v_baseline.baseline_version <> v_original_row.inventory_baseline_version THEN
                RAISE EXCEPTION 'Original inventory baseline provenance is missing or inconsistent'
                    USING ERRCODE = '55000';
            END IF;

            IF v_original_row.inventory_movement_id IS NULL THEN
                IF v_current_stock IS DISTINCT FROM v_baseline.baseline_stock_quantity THEN
                    RAISE EXCEPTION 'Delta-zero inventory provenance does not match baseline stock'
                        USING ERRCODE = '55000';
                END IF;
            ELSIF NOT EXISTS (
                SELECT 1
                  FROM public.inventory_movements m
                 WHERE m.id = v_original_row.inventory_movement_id
                   AND m.supermarket_id = p_supermarket_id
                   AND m.product_id = v_product_id
                   AND m.movement_type = 'adjustment'
                   AND m.quantity_delta = v_current_stock - v_baseline.baseline_stock_quantity
                   AND m.csv_import_id = v_original.id
                   AND m.csv_source_row_number = v_original_row.source_row_number
                   AND m.idempotency_key = pg_catalog.format(
                       'csv-inventory:%s:%s', v_original.id,
                       v_original_row.source_row_number
                   )
                   AND m.reference = pg_catalog.format(
                       'CSV import %s row %s', v_original.id,
                       v_original_row.source_row_number
                   )
                   AND m.reason = 'Ajuste de saldo mediante importación CSV'
                   AND m.created_by = v_original_row.created_by
            ) THEN
                RAISE EXCEPTION 'Exact inventory movement provenance is missing or inconsistent'
                    USING ERRCODE = '55000';
            END IF;

            INSERT INTO private.pri_csv_import_inventory_baselines (
                import_id, supermarket_id, product_id, inventory_id,
                baseline_version, baseline_stock_quantity, baseline_minimum_stock
            )
            VALUES (
                p_recovery_import_id, p_supermarket_id, v_baseline.product_id,
                v_baseline.inventory_id, v_baseline.baseline_version,
                v_baseline.baseline_stock_quantity, v_baseline.baseline_minimum_stock
            )
            ON CONFLICT (import_id, supermarket_id, product_id) DO NOTHING;

            INSERT INTO public.csv_import_rows (
                import_id, supermarket_id, source_row_number,
                row_fingerprint, fingerprint_key_version, fingerprint_occurrence,
                status, target_table, target_record_id, created_by,
                inventory_product_id, inventory_movement_id,
                inventory_baseline_version, inventory_post_version
            )
            VALUES (
                p_recovery_import_id, p_supermarket_id, v_source_rows[1],
                v_fingerprint, 1, v_occurrence,
                'committed', 'inventory', v_original_row.target_record_id, v_actor,
                v_product_id, v_original_row.inventory_movement_id,
                v_original_row.inventory_baseline_version,
                v_original_row.inventory_post_version
            );
            v_matched_rows := v_matched_rows || v_source_rows;
        ELSIF v_match_count = 0 THEN
            SELECT * INTO v_baseline
              FROM private.pri_csv_import_inventory_baselines b
             WHERE b.import_id = v_original.id
               AND b.supermarket_id = p_supermarket_id
               AND b.product_id = v_product_id;

            IF NOT FOUND OR v_inventory_id IS NULL
               OR v_inventory_id <> v_baseline.inventory_id
               OR v_current_version <> v_baseline.baseline_version THEN
                RAISE EXCEPTION 'Inventory changed after baseline; replay is blocked'
                    USING ERRCODE = '55000';
            END IF;

            INSERT INTO private.pri_csv_import_inventory_baselines (
                import_id, supermarket_id, product_id, inventory_id,
                baseline_version, baseline_stock_quantity, baseline_minimum_stock
            )
            VALUES (
                p_recovery_import_id, p_supermarket_id, v_product_id,
                v_baseline.inventory_id, v_baseline.baseline_version,
                v_baseline.baseline_stock_quantity, v_baseline.baseline_minimum_stock
            )
            ON CONFLICT (import_id, supermarket_id, product_id) DO NOTHING;

            v_replay_rows := v_replay_rows || v_source_rows;
        ELSE
            RAISE EXCEPTION 'Inventory fingerprint provenance is ambiguous'
                USING ERRCODE = '55000';
        END IF;
    END LOOP;

    UPDATE public.csv_imports
       SET status = 'processing'
     WHERE id = p_recovery_import_id
       AND supermarket_id = p_supermarket_id
       AND status IN ('pending', 'processing');

    UPDATE public.csv_import_recovery_attempts
       SET status = 'processing', updated_at = pg_catalog.now()
     WHERE id = v_attempt.id
       AND supermarket_id = p_supermarket_id
       AND status IN ('claimed', 'processing');

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true, 'status', 'processing',
        'matched_rows', pg_catalog.to_jsonb(v_matched_rows),
        'replay_rows', pg_catalog.to_jsonb(v_replay_rows),
        'matched_count', cardinality(v_matched_rows),
        'replay_count', cardinality(v_replay_rows)
    );
END;
$function$;

CREATE OR REPLACE FUNCTION private.pri_match_csv_import_recovery_rows(
    p_recovery_import_id bigint,
    p_supermarket_id bigint,
    p_candidates jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_type text;
BEGIN
    SELECT i.import_type INTO v_type
      FROM public.csv_import_recovery_attempts a
      JOIN public.csv_imports i
        ON i.id = a.original_import_id
       AND i.supermarket_id = a.supermarket_id
     WHERE a.recovery_import_id = p_recovery_import_id
       AND a.supermarket_id = p_supermarket_id;

    IF v_type = 'inventory' THEN
        RETURN private.pri_match_inventory_recovery_rows(
            p_recovery_import_id, p_supermarket_id, p_candidates
        );
    END IF;

    RETURN private.pri_match_csv_import_recovery_rows_non_inventory(
        p_recovery_import_id, p_supermarket_id, p_candidates
    );
END;
$function$;

CREATE OR REPLACE FUNCTION public.pri_match_csv_import_recovery_rows(
    p_recovery_import_id bigint,
    p_supermarket_id bigint,
    p_candidates jsonb
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_match_csv_import_recovery_rows(
        p_recovery_import_id, p_supermarket_id, p_candidates
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_match_inventory_recovery_rows(bigint,bigint,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION private.pri_match_csv_import_recovery_rows_non_inventory(bigint,bigint,jsonb)
    FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION private.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION public.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;

GRANT EXECUTE ON FUNCTION private.pri_match_inventory_recovery_rows(bigint,bigint,jsonb)
    TO authenticated;
GRANT EXECUTE ON FUNCTION private.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)
    TO authenticated;
GRANT EXECUTE ON FUNCTION public.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)
    TO authenticated;

COMMENT ON TABLE private.pri_csv_import_inventory_baselines IS
    'Immutable per-import/product inventory baseline. Recovery may replay only when the durable inventory state version still equals this baseline.';
COMMENT ON FUNCTION private.pri_capture_csv_inventory_baseline(bigint,bigint,bigint[]) IS
    'Captures a stable per-product inventory baseline before the first snapshot write; creates missing zero-stock rows and locks products in deterministic order.';
COMMENT ON FUNCTION private.pri_import_inventory_snapshot(bigint,bigint,bigint,numeric,numeric,integer) IS
    'Applies an inventory snapshot only against its captured baseline and atomically records exact movement ID plus baseline/post state versions in the row ledger.';
COMMENT ON FUNCTION private.pri_match_inventory_recovery_rows(bigint,bigint,jsonb) IS
    'Matches inventory rows only when exact movement/version provenance is intact; unmatched rows replay only at the unchanged original baseline version.';
COMMIT;

COMMENT ON COLUMN public.inventory_movements.csv_import_id IS
    'Original CSV import that produced this inventory movement; null for manual movements.';
COMMENT ON COLUMN public.inventory_movements.csv_source_row_number IS
    'Source row number in the CSV import that produced this movement.';
COMMENT ON COLUMN public.inventory_movements.idempotency_key IS
    'Deterministic branch-scoped key csv-inventory:<import_id>:<source_row_number>, unique for imported movements.';

COMMENT ON POLICY inventory_movements_csv_provenance_rpc_only ON public.inventory_movements IS
    'Authenticated clients may insert manual movements only; import provenance is written by the private atomic inventory import RPC.';
