BEGIN;

-- Server-side candidate matching for corrected/reordered recovery files.
-- Only opaque row-number results are returned; HMAC values and Vault keys stay private.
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
    v_actor uuid := auth.uid();
    v_attempt public.csv_import_recovery_attempts%ROWTYPE;
    v_original public.csv_imports%ROWTYPE;
    v_recovery public.csv_imports%ROWTYPE;
    v_item jsonb;
    v_payload jsonb;
    v_source_rows integer[];
    v_seen_rows integer[] := ARRAY[]::integer[];
    v_matched_rows integer[] := ARRAY[]::integer[];
    v_replay_rows integer[] := ARRAY[]::integer[];
    v_fingerprint text;
    v_occurrence integer;
    v_occurrences jsonb := '{}'::jsonb;
    v_expected_target text;
    v_match_count integer;
    v_target_id bigint;
    v_target_table_count integer;
    v_target_id_count integer;
    v_existing_count integer;
    v_existing_target_id bigint;
    v_total_rows integer := 0;
    v_item_count integer := 0;
BEGIN
    IF v_actor IS NULL
       OR p_recovery_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_candidates IS NULL
       OR jsonb_typeof(p_candidates) IS DISTINCT FROM 'array'
       OR jsonb_array_length(p_candidates) = 0
       OR jsonb_array_length(p_candidates) > 10000
       OR octet_length(p_candidates::text) > 10485760 THEN
        RAISE EXCEPTION 'Invalid recovery matching request' USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.read')
       OR NOT private.has_permission(p_supermarket_id, 'imports.create') THEN
        RAISE EXCEPTION 'Not authorized to match recovery rows' USING ERRCODE = '42501';
    END IF;

    SELECT a.* INTO v_attempt
      FROM public.csv_import_recovery_attempts a
     WHERE a.recovery_import_id = p_recovery_import_id
       AND a.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_attempt.created_by IS DISTINCT FROM v_actor
       OR v_attempt.status NOT IN ('claimed', 'processing') THEN
        RAISE EXCEPTION 'Recovery attempt is not available for matching'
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

    IF v_original.id IS NULL
       OR v_recovery.id IS NULL
       OR v_original.uploaded_by IS DISTINCT FROM v_actor
       OR v_recovery.uploaded_by IS DISTINCT FROM v_actor
       OR v_original.status NOT IN ('partial', 'failed')
       OR v_recovery.status NOT IN ('pending', 'processing')
       OR v_original.import_type IS DISTINCT FROM v_recovery.import_type THEN
        RAISE EXCEPTION 'Original and recovery imports are not eligible for matching'
            USING ERRCODE = '55000';
    END IF;

    IF EXISTS (
        SELECT 1
          FROM public.csv_import_rows r
         WHERE r.import_id = v_original.id
           AND r.supermarket_id = p_supermarket_id
           AND r.status = 'committed'
           AND r.fingerprint_key_version IS DISTINCT FROM 1
    ) THEN
        RAISE EXCEPTION 'Original import uses an unsupported fingerprint key version'
            USING ERRCODE = '55000';
    END IF;

    CASE v_original.import_type
        WHEN 'products' THEN v_expected_target := 'products';
        WHEN 'daily_sales' THEN v_expected_target := 'daily_sales';
        WHEN 'prices' THEN v_expected_target := 'price_history';
        WHEN 'individual_sales' THEN v_expected_target := 'sales';
        WHEN 'inventory' THEN
            RAISE EXCEPTION 'Inventory recovery requires a verified movement watermark'
                USING ERRCODE = '55000';
        ELSE
            RAISE EXCEPTION 'Unsupported recovery import type' USING ERRCODE = '22023';
    END CASE;

    FOR v_item IN SELECT value FROM jsonb_array_elements(p_candidates)
    LOOP
        v_item_count := v_item_count + 1;

        IF jsonb_typeof(v_item) IS DISTINCT FROM 'object'
           OR (v_item - ARRAY['source_row_numbers', 'payload']::text[]) <> '{}'::jsonb
           OR jsonb_typeof(v_item->'source_row_numbers') IS DISTINCT FROM 'array'
           OR jsonb_array_length(v_item->'source_row_numbers') = 0
           OR jsonb_array_length(v_item->'source_row_numbers') > 10000
           OR jsonb_typeof(v_item->'payload') IS DISTINCT FROM 'object' THEN
            RAISE EXCEPTION 'Invalid recovery candidate envelope' USING ERRCODE = '22023';
        END IF;

        SELECT array_agg(value::integer ORDER BY ordinality)
          INTO v_source_rows
          FROM jsonb_array_elements_text(v_item->'source_row_numbers')
               WITH ORDINALITY AS src(value, ordinality);

        IF v_source_rows IS NULL
           OR cardinality(v_source_rows) <> jsonb_array_length(v_item->'source_row_numbers')
           OR array_position(v_source_rows, NULL) IS NOT NULL
           OR EXISTS (
                SELECT 1 FROM unnest(v_source_rows) AS n
                 WHERE n < 2 OR n > 10001
           )
           OR cardinality(ARRAY(SELECT DISTINCT n FROM unnest(v_source_rows) AS n))
                <> cardinality(v_source_rows)
           OR (v_original.import_type <> 'individual_sales'
               AND cardinality(v_source_rows) <> 1) THEN
            RAISE EXCEPTION 'Invalid or repeated source row numbers' USING ERRCODE = '22023';
        END IF;

        IF EXISTS (
            SELECT 1 FROM unnest(v_source_rows) AS n
             WHERE n = ANY(v_seen_rows)
        ) THEN
            RAISE EXCEPTION 'A recovery source row was supplied more than once'
                USING ERRCODE = '22023';
        END IF;

        v_seen_rows := v_seen_rows || v_source_rows;
        v_total_rows := v_total_rows + cardinality(v_source_rows);

        IF v_total_rows > 10000 THEN
            RAISE EXCEPTION 'Recovery candidate batch exceeds row limit'
                USING ERRCODE = '22023';
        END IF;

        v_payload := v_item->'payload';
        v_fingerprint := private.pri_import_row_hmac(
            p_supermarket_id, v_original.import_type, v_payload
        );

        v_occurrence := COALESCE((v_occurrences->>v_fingerprint)::integer, 0) + 1;
        v_occurrences := jsonb_set(
            v_occurrences, ARRAY[v_fingerprint], to_jsonb(v_occurrence), true
        );

        SELECT count(*), min(r.target_record_id), count(DISTINCT r.target_table),
               count(DISTINCT r.target_record_id)
          INTO v_match_count, v_target_id, v_target_table_count, v_target_id_count
          FROM public.csv_import_rows r
         WHERE r.import_id = v_original.id
           AND r.supermarket_id = p_supermarket_id
           AND r.status = 'committed'
           AND r.row_fingerprint = v_fingerprint
           AND r.fingerprint_key_version = 1
           AND r.fingerprint_occurrence = v_occurrence;

        IF v_match_count = 0 THEN
            v_replay_rows := v_replay_rows || v_source_rows;
            CONTINUE;
        END IF;

        IF v_match_count <> cardinality(v_source_rows)
           OR v_target_table_count <> 1
           OR v_target_id_count <> 1
           OR EXISTS (
                SELECT 1
                  FROM public.csv_import_rows r
                 WHERE r.import_id = v_original.id
                   AND r.supermarket_id = p_supermarket_id
                   AND r.status = 'committed'
                   AND r.row_fingerprint = v_fingerprint
                   AND r.fingerprint_key_version = 1
                   AND r.fingerprint_occurrence = v_occurrence
                   AND r.target_table IS DISTINCT FROM v_expected_target
           ) THEN
            RAISE EXCEPTION 'Recovery candidate has ambiguous committed provenance'
                USING ERRCODE = '55000';
        END IF;

        SELECT count(*), min(r.target_record_id)
          INTO v_existing_count, v_existing_target_id
          FROM public.csv_import_rows r
         WHERE r.import_id = p_recovery_import_id
           AND r.supermarket_id = p_supermarket_id
           AND r.source_row_number = ANY(v_source_rows);

        IF v_existing_count = 0 THEN
            INSERT INTO public.csv_import_rows (
                import_id, supermarket_id, source_row_number,
                status, target_table, target_record_id, created_by
            )
            SELECT p_recovery_import_id, p_supermarket_id, n,
                   'committed', v_expected_target, v_target_id, v_actor
              FROM unnest(v_source_rows) AS n;
        ELSIF v_existing_count <> cardinality(v_source_rows)
           OR EXISTS (
                SELECT 1
                  FROM public.csv_import_rows r
                 WHERE r.import_id = p_recovery_import_id
                   AND r.supermarket_id = p_supermarket_id
                   AND r.source_row_number = ANY(v_source_rows)
                   AND (
                       r.status <> 'committed'
                       OR r.target_table IS DISTINCT FROM v_expected_target
                       OR r.target_record_id IS DISTINCT FROM v_target_id
                   )
           ) THEN
            RAISE EXCEPTION 'Recovery candidate conflicts with existing child provenance'
                USING ERRCODE = '55000';
        END IF;

        v_matched_rows := v_matched_rows || v_source_rows;
    END LOOP;

    UPDATE public.csv_imports
       SET status = 'processing', updated_at = pg_catalog.now()
     WHERE id = p_recovery_import_id
       AND supermarket_id = p_supermarket_id
       AND status IN ('pending', 'processing');

    UPDATE public.csv_import_recovery_attempts
       SET status = 'processing', updated_at = pg_catalog.now()
     WHERE id = v_attempt.id
       AND supermarket_id = p_supermarket_id
       AND status IN ('claimed', 'processing');

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'status', 'processing',
        'matched_rows', to_jsonb(v_matched_rows),
        'replay_rows', to_jsonb(v_replay_rows),
        'matched_count', cardinality(v_matched_rows),
        'replay_count', cardinality(v_replay_rows),
        'candidate_count', v_item_count
    );
END;
$function$;

CREATE OR REPLACE FUNCTION private.pri_finalize_csv_import_recovery(
    p_recovery_import_id bigint,
    p_supermarket_id bigint,
    p_expected_source_rows integer[]
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_actor uuid := auth.uid();
    v_attempt public.csv_import_recovery_attempts%ROWTYPE;
    v_committed bigint;
    v_rejected bigint;
    v_unknown bigint;
    v_unresolved bigint;
    v_total bigint;
    v_status text;
BEGIN
    IF v_actor IS NULL
       OR p_recovery_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_expected_source_rows IS NULL
       OR cardinality(p_expected_source_rows) < 1
       OR cardinality(p_expected_source_rows) > 10000
       OR cardinality(ARRAY(
            SELECT DISTINCT n FROM unnest(p_expected_source_rows) AS n
       )) <> cardinality(p_expected_source_rows)
       OR array_position(p_expected_source_rows, NULL) IS NOT NULL
       OR EXISTS (
            SELECT 1 FROM unnest(p_expected_source_rows) AS n
             WHERE n < 2 OR n > 10001
       ) THEN
        RAISE EXCEPTION 'Invalid recovery finalization request' USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.read')
       OR NOT private.has_permission(p_supermarket_id, 'imports.create') THEN
        RAISE EXCEPTION 'Not authorized to finalize recovery' USING ERRCODE = '42501';
    END IF;

    SELECT a.* INTO v_attempt
      FROM public.csv_import_recovery_attempts a
     WHERE a.recovery_import_id = p_recovery_import_id
       AND a.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_attempt.created_by IS DISTINCT FROM v_actor
       OR v_attempt.status NOT IN ('claimed', 'processing', 'unknown') THEN
        RAISE EXCEPTION 'Recovery attempt is not available for finalization'
            USING ERRCODE = '55000';
    END IF;

    PERFORM 1
      FROM public.csv_imports i
     WHERE i.id = v_attempt.original_import_id
       AND i.supermarket_id = p_supermarket_id
       AND i.uploaded_by = v_actor
       AND i.status IN ('partial', 'failed')
     FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Original import is no longer eligible for recovery'
            USING ERRCODE = '55000';
    END IF;

    PERFORM 1
      FROM public.csv_imports i
     WHERE i.id = p_recovery_import_id
       AND i.supermarket_id = p_supermarket_id
       AND i.uploaded_by = v_actor
       AND i.status = 'processing'
     FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Recovery import is not processing'
            USING ERRCODE = '55000';
    END IF;

    SELECT
        count(*) FILTER (WHERE r.status = 'committed'),
        count(*) FILTER (WHERE r.status = 'rejected'),
        count(*) FILTER (WHERE r.status = 'unknown'),
        count(*) FILTER (WHERE r.status IN ('pending', 'processing')),
        count(*)
      INTO v_committed, v_rejected, v_unknown, v_unresolved, v_total
      FROM public.csv_import_rows r
     WHERE r.import_id = p_recovery_import_id
       AND r.supermarket_id = p_supermarket_id;

    IF v_total <> cardinality(p_expected_source_rows)
       OR EXISTS (
            SELECT 1
              FROM unnest(p_expected_source_rows) AS expected(row_number)
             WHERE NOT EXISTS (
                SELECT 1 FROM public.csv_import_rows r
                 WHERE r.import_id = p_recovery_import_id
                   AND r.supermarket_id = p_supermarket_id
                   AND r.source_row_number = expected.row_number
             )
       )
       OR EXISTS (
            SELECT 1
              FROM public.csv_import_rows r
             WHERE r.import_id = p_recovery_import_id
               AND r.supermarket_id = p_supermarket_id
               AND NOT (r.source_row_number = ANY(p_expected_source_rows))
       ) THEN
        v_unresolved := v_unresolved + abs(v_total - cardinality(p_expected_source_rows)) + 1;
    END IF;

    IF v_unknown > 0 OR v_unresolved > 0 THEN
        UPDATE public.csv_import_recovery_attempts
           SET status = CASE WHEN v_unknown > 0 THEN 'unknown' ELSE 'processing' END,
               updated_at = pg_catalog.now()
         WHERE id = v_attempt.id;

        RETURN pg_catalog.jsonb_build_object(
            'accepted', true,
            'status', 'processing',
            'committed', v_committed,
            'rejected', v_rejected,
            'unknown', v_unknown,
            'unresolved', v_unresolved
        );
    END IF;

    IF v_committed > 0 AND v_rejected = 0 THEN
        v_status := 'completed';
    ELSIF v_committed > 0 AND v_rejected > 0 THEN
        v_status := 'partial';
    ELSIF v_committed = 0 AND v_rejected > 0 THEN
        v_status := 'failed';
    ELSE
        RAISE EXCEPTION 'Recovery has no terminal row outcomes'
            USING ERRCODE = '55000';
    END IF;

    UPDATE public.csv_imports
       SET status = v_status,
           rows_processed = v_committed,
           rows_failed = v_rejected,
           updated_at = pg_catalog.now()
     WHERE id = p_recovery_import_id
       AND supermarket_id = p_supermarket_id;

    UPDATE public.csv_import_recovery_attempts
       SET status = v_status,
           finished_at = pg_catalog.now(),
           updated_at = pg_catalog.now(),
           failure_code = CASE WHEN v_status = 'failed' THEN 'NO_ROWS_COMMITTED' ELSE NULL END
     WHERE id = v_attempt.id
       AND supermarket_id = p_supermarket_id;

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'status', v_status,
        'committed', v_committed,
        'rejected', v_rejected,
        'unknown', 0,
        'unresolved', 0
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

CREATE OR REPLACE FUNCTION public.pri_finalize_csv_import_recovery(
    p_recovery_import_id bigint,
    p_supermarket_id bigint,
    p_expected_source_rows integer[]
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_finalize_csv_import_recovery(
        p_recovery_import_id, p_supermarket_id, p_expected_source_rows
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION private.pri_finalize_csv_import_recovery(bigint,bigint,integer[])
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_finalize_csv_import_recovery(bigint,bigint,integer[])
    FROM PUBLIC, anon;

GRANT USAGE ON SCHEMA private TO authenticated;
GRANT EXECUTE ON FUNCTION private.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)
    TO authenticated;
GRANT EXECUTE ON FUNCTION private.pri_finalize_csv_import_recovery(bigint,bigint,integer[])
    TO authenticated;
GRANT EXECUTE ON FUNCTION public.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)
    TO authenticated;
GRANT EXECUTE ON FUNCTION public.pri_finalize_csv_import_recovery(bigint,bigint,integer[])
    TO authenticated;

COMMENT ON FUNCTION private.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb) IS
    'Matches corrected/reordered recovery candidates against committed HMAC provenance in the original import. Returns source row numbers only, never fingerprints or Vault key material. Inventory is blocked until a movement watermark exists.';
COMMENT ON FUNCTION private.pri_finalize_csv_import_recovery(bigint,bigint,integer[]) IS
    'Derives recovery terminal state from the complete child row ledger; missing, unknown, pending or processing rows keep the attempt active.';

COMMIT;
