BEGIN;

GRANT USAGE ON SCHEMA private TO authenticated, service_role;

CREATE OR REPLACE FUNCTION private.pri_record_import_row_outcomes(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_outcomes jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_actor uuid := auth.uid();
    v_import public.csv_imports%ROWTYPE;
    v_item jsonb;
    v_row_number integer;
    v_ledger_id bigint;
    v_status text;
    v_error_code text;
    v_recorded integer := 0;
    v_preserved integer := 0;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'Authentication required' USING ERRCODE = '42501';
    END IF;

    IF p_import_id IS NULL OR p_supermarket_id IS NULL
       OR p_outcomes IS NULL OR jsonb_typeof(p_outcomes) <> 'array'
       OR jsonb_array_length(p_outcomes) = 0
       OR jsonb_array_length(p_outcomes) > 10000 THEN
        RAISE EXCEPTION 'Invalid import outcome batch' USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.create') THEN
        RAISE EXCEPTION 'Not authorized to record import outcomes' USING ERRCODE = '42501';
    END IF;

    -- Use the same parent-row lock as every atomic writer. This serializes
    -- outcome recording against a still-running writer transaction.
    SELECT * INTO v_import
    FROM public.csv_imports i
    WHERE i.id = p_import_id
      AND i.supermarket_id = p_supermarket_id
    FOR UPDATE;

    IF NOT FOUND OR v_import.status <> 'processing'
       OR v_import.uploaded_by IS DISTINCT FROM v_actor THEN
        RAISE EXCEPTION 'Import record, actor, status or branch mismatch'
            USING ERRCODE = '42501';
    END IF;

    -- Validate the complete batch before writing any ledger row.
    IF EXISTS (
        SELECT 1
        FROM jsonb_array_elements(p_outcomes) AS e(item)
        WHERE jsonb_typeof(e.item) <> 'object'
           OR NOT (e.item ? 'source_row_number')
           OR NOT (e.item ? 'status')
           OR NOT (e.item ? 'error_code')
           OR (e.item - 'source_row_number' - 'status' - 'error_code') <> '{}'::jsonb
           OR jsonb_typeof(e.item->'source_row_number') <> 'number'
           OR (e.item->>'source_row_number') !~ '^[0-9]+
    ) THEN
        RAISE EXCEPTION 'Invalid import outcome entry shape' USING ERRCODE = '22023';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_outcomes)
             AS x(source_row_number integer, status text, error_code text)
        WHERE x.source_row_number IS NULL
           OR x.source_row_number < 2
           OR x.source_row_number > 10001
           OR x.status NOT IN ('rejected', 'unknown')
           OR x.error_code !~ '^[A-Z0-9_]{1,64}$'
           OR x.error_code NOT IN (
                'VALIDATION_ERROR',
                'DUPLICATE_ROW',
                'MISSING_PRODUCT',
                'TICKET_REJECTED',
                'WRITE_REJECTED',
                'UNKNOWN_RPC_OUTCOME'
           )
    ) OR (
        SELECT count(*) <> count(DISTINCT x.source_row_number)
        FROM jsonb_to_recordset(p_outcomes)
             AS x(source_row_number integer, status text, error_code text)
    ) THEN
        RAISE EXCEPTION 'Invalid or duplicate import outcome values' USING ERRCODE = '22023';
    END IF;

    FOR v_item IN SELECT value FROM jsonb_array_elements(p_outcomes)
    LOOP
        v_row_number := (v_item->>'source_row_number')::integer;
        v_status := v_item->>'status';
        v_error_code := v_item->>'error_code';

        INSERT INTO public.csv_import_rows (
            import_id, supermarket_id, source_row_number,
            status, error_code, created_by
        )
        VALUES (
            p_import_id, p_supermarket_id, v_row_number,
            v_status, v_error_code, v_actor
        )
        ON CONFLICT (import_id, source_row_number) DO UPDATE
        SET status = EXCLUDED.status,
            error_code = EXCLUDED.error_code,
            updated_at = pg_catalog.now()
        WHERE public.csv_import_rows.status IN ('pending', 'processing')
        RETURNING id INTO v_ledger_id;

        IF FOUND THEN
            v_recorded := v_recorded + 1;
        ELSE
            v_preserved := v_preserved + 1;
        END IF;
    END LOOP;

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'recorded', v_recorded,
        'preserved_terminal', v_preserved
    );
END;
$function$;

CREATE OR REPLACE FUNCTION public.pri_record_import_row_outcomes(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_outcomes jsonb
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_record_import_row_outcomes(
        p_import_id, p_supermarket_id, p_outcomes
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    TO authenticated, service_role;

COMMENT ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
IS 'Records bounded rejected/unknown source-row outcomes under the import parent lock; committed provenance is immutable.';
COMMENT ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
IS 'Authenticated PostgREST invoker adapter for durable CSV import row outcomes.';

COMMIT;

           OR jsonb_typeof(e.item->'status') <> 'string'
           OR jsonb_typeof(e.item->'error_code') <> 'string'
    ) THEN
        RAISE EXCEPTION 'Invalid import outcome entry shape' USING ERRCODE = '22023';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_outcomes)
             AS x(source_row_number integer, status text, error_code text)
        WHERE x.source_row_number IS NULL
           OR x.source_row_number < 2
           OR x.source_row_number > 10001
           OR x.status NOT IN ('rejected', 'unknown')
           OR x.error_code !~ '^[A-Z0-9_]{1,64}$'
           OR x.error_code NOT IN (
                'VALIDATION_ERROR',
                'DUPLICATE_ROW',
                'MISSING_PRODUCT',
                'TICKET_REJECTED',
                'WRITE_REJECTED',
                'UNKNOWN_RPC_OUTCOME'
           )
    ) OR (
        SELECT count(*) <> count(DISTINCT x.source_row_number)
        FROM jsonb_to_recordset(p_outcomes)
             AS x(source_row_number integer, status text, error_code text)
    ) THEN
        RAISE EXCEPTION 'Invalid or duplicate import outcome values' USING ERRCODE = '22023';
    END IF;

    FOR v_item IN SELECT value FROM jsonb_array_elements(p_outcomes)
    LOOP
        v_row_number := (v_item->>'source_row_number')::integer;
        v_status := v_item->>'status';
        v_error_code := v_item->>'error_code';

        INSERT INTO public.csv_import_rows (
            import_id, supermarket_id, source_row_number,
            status, error_code, created_by
        )
        VALUES (
            p_import_id, p_supermarket_id, v_row_number,
            v_status, v_error_code, v_actor
        )
        ON CONFLICT (import_id, source_row_number) DO UPDATE
        SET status = EXCLUDED.status,
            error_code = EXCLUDED.error_code,
            updated_at = pg_catalog.now()
        WHERE public.csv_import_rows.status IN ('pending', 'processing')
        RETURNING id INTO v_row_number;

        IF FOUND THEN
            v_recorded := v_recorded + 1;
        ELSE
            v_preserved := v_preserved + 1;
        END IF;
    END LOOP;

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'recorded', v_recorded,
        'preserved_terminal', v_preserved
    );
END;
$function$;

CREATE OR REPLACE FUNCTION public.pri_record_import_row_outcomes(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_outcomes jsonb
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_record_import_row_outcomes(
        p_import_id, p_supermarket_id, p_outcomes
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    TO authenticated, service_role;

COMMENT ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
IS 'Records bounded rejected/unknown source-row outcomes under the import parent lock; committed provenance is immutable.';
COMMENT ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
IS 'Authenticated PostgREST invoker adapter for durable CSV import row outcomes.';

COMMIT;

           OR jsonb_typeof(e.item->'status') <> 'string'
           OR jsonb_typeof(e.item->'error_code') <> 'string'
    ) THEN
        RAISE EXCEPTION 'Invalid import outcome entry shape' USING ERRCODE = '22023';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_outcomes)
             AS x(source_row_number integer, status text, error_code text)
        WHERE x.source_row_number IS NULL
           OR x.source_row_number < 2
           OR x.source_row_number > 10001
           OR x.status NOT IN ('rejected', 'unknown')
           OR x.error_code !~ '^[A-Z0-9_]{1,64}$'
           OR x.error_code NOT IN (
                'VALIDATION_ERROR',
                'DUPLICATE_ROW',
                'MISSING_PRODUCT',
                'TICKET_REJECTED',
                'WRITE_REJECTED',
                'UNKNOWN_RPC_OUTCOME'
           )
    ) OR (
        SELECT count(*) <> count(DISTINCT x.source_row_number)
        FROM jsonb_to_recordset(p_outcomes)
             AS x(source_row_number integer, status text, error_code text)
    ) THEN
        RAISE EXCEPTION 'Invalid or duplicate import outcome values' USING ERRCODE = '22023';
    END IF;

    FOR v_item IN SELECT value FROM jsonb_array_elements(p_outcomes)
    LOOP
        v_row_number := (v_item->>'source_row_number')::integer;
        v_status := v_item->>'status';
        v_error_code := v_item->>'error_code';

        INSERT INTO public.csv_import_rows (
            import_id, supermarket_id, source_row_number,
            status, error_code, created_by
        )
        VALUES (
            p_import_id, p_supermarket_id, v_row_number,
            v_status, v_error_code, v_actor
        )
        ON CONFLICT (import_id, source_row_number) DO UPDATE
        SET status = EXCLUDED.status,
            error_code = EXCLUDED.error_code,
            updated_at = pg_catalog.now()
        WHERE public.csv_import_rows.status IN ('pending', 'processing')
        RETURNING id INTO v_ledger_id;

        IF FOUND THEN
            v_recorded := v_recorded + 1;
        ELSE
            v_preserved := v_preserved + 1;
        END IF;
    END LOOP;

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'recorded', v_recorded,
        'preserved_terminal', v_preserved
    );
END;
$function$;

CREATE OR REPLACE FUNCTION public.pri_record_import_row_outcomes(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_outcomes jsonb
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_record_import_row_outcomes(
        p_import_id, p_supermarket_id, p_outcomes
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    TO authenticated, service_role;

COMMENT ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
IS 'Records bounded rejected/unknown source-row outcomes under the import parent lock; committed provenance is immutable.';
COMMENT ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
IS 'Authenticated PostgREST invoker adapter for durable CSV import row outcomes.';

COMMIT;

           OR jsonb_typeof(e.item->'status') <> 'string'
           OR jsonb_typeof(e.item->'error_code') <> 'string'
    ) THEN
        RAISE EXCEPTION 'Invalid import outcome entry shape' USING ERRCODE = '22023';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_outcomes)
             AS x(source_row_number integer, status text, error_code text)
        WHERE x.source_row_number IS NULL
           OR x.source_row_number < 2
           OR x.source_row_number > 10001
           OR x.status NOT IN ('rejected', 'unknown')
           OR x.error_code !~ '^[A-Z0-9_]{1,64}$'
           OR x.error_code NOT IN (
                'VALIDATION_ERROR',
                'DUPLICATE_ROW',
                'MISSING_PRODUCT',
                'TICKET_REJECTED',
                'WRITE_REJECTED',
                'UNKNOWN_RPC_OUTCOME'
           )
    ) OR (
        SELECT count(*) <> count(DISTINCT x.source_row_number)
        FROM jsonb_to_recordset(p_outcomes)
             AS x(source_row_number integer, status text, error_code text)
    ) THEN
        RAISE EXCEPTION 'Invalid or duplicate import outcome values' USING ERRCODE = '22023';
    END IF;

    FOR v_item IN SELECT value FROM jsonb_array_elements(p_outcomes)
    LOOP
        v_row_number := (v_item->>'source_row_number')::integer;
        v_status := v_item->>'status';
        v_error_code := v_item->>'error_code';

        INSERT INTO public.csv_import_rows (
            import_id, supermarket_id, source_row_number,
            status, error_code, created_by
        )
        VALUES (
            p_import_id, p_supermarket_id, v_row_number,
            v_status, v_error_code, v_actor
        )
        ON CONFLICT (import_id, source_row_number) DO UPDATE
        SET status = EXCLUDED.status,
            error_code = EXCLUDED.error_code,
            updated_at = pg_catalog.now()
        WHERE public.csv_import_rows.status IN ('pending', 'processing')
        RETURNING id INTO v_row_number;

        IF FOUND THEN
            v_recorded := v_recorded + 1;
        ELSE
            v_preserved := v_preserved + 1;
        END IF;
    END LOOP;

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'recorded', v_recorded,
        'preserved_terminal', v_preserved
    );
END;
$function$;

CREATE OR REPLACE FUNCTION public.pri_record_import_row_outcomes(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_outcomes jsonb
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_record_import_row_outcomes(
        p_import_id, p_supermarket_id, p_outcomes
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
    TO authenticated, service_role;

COMMENT ON FUNCTION private.pri_record_import_row_outcomes(bigint,bigint,jsonb)
IS 'Records bounded rejected/unknown source-row outcomes under the import parent lock; committed provenance is immutable.';
COMMENT ON FUNCTION public.pri_record_import_row_outcomes(bigint,bigint,jsonb)
IS 'Authenticated PostgREST invoker adapter for durable CSV import row outcomes.';

COMMIT;
