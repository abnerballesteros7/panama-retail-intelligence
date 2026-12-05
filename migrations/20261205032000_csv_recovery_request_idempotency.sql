BEGIN;

ALTER TABLE public.csv_import_recovery_attempts
    ADD COLUMN request_key text,
    ADD COLUMN request_manifest jsonb;

ALTER TABLE public.csv_import_recovery_attempts
    ADD CONSTRAINT csv_import_recovery_attempts_request_key_check
    CHECK (
        (request_key IS NULL AND request_manifest IS NULL)
        OR (
            request_key IS NOT NULL
            AND request_manifest IS NOT NULL
            AND request_key ~ '^[a-f0-9]{64}

ALTER TABLE public.csv_import_recovery_attempts
    ADD CONSTRAINT csv_import_recovery_attempts_request_manifest_check
    CHECK (
        request_manifest IS NULL
        OR (
            jsonb_typeof(request_manifest) = 'object'
            AND pg_catalog.octet_length(request_manifest::text) <= 10485760
        )
    );
CREATE UNIQUE INDEX csv_import_recovery_attempts_request_key_unique
    ON public.csv_import_recovery_attempts (original_import_id, request_key)
    WHERE request_key IS NOT NULL;

DROP FUNCTION public.pri_claim_csv_import_recovery(bigint,bigint,text);
DROP FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text);

CREATE OR REPLACE FUNCTION private.pri_claim_csv_import_recovery(
    p_original_import_id bigint,
    p_supermarket_id bigint,
    p_recovery_file_name text,
    p_request_manifest jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_actor uuid := auth.uid();
    v_original public.csv_imports%ROWTYPE;
    v_existing public.csv_import_recovery_attempts%ROWTYPE;
    v_existing_count bigint;
    v_recovery_import_id bigint;
    v_attempt_id bigint;
    v_committed bigint;
    v_rejected bigint;
    v_unknown bigint;
    v_unresolved bigint;
    v_total bigint;
    v_request_key text;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'Authentication required' USING ERRCODE = '42501';
    END IF;

    IF p_original_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_recovery_file_name IS NULL
       OR pg_catalog.length(pg_catalog.btrim(p_recovery_file_name)) = 0
       OR pg_catalog.length(p_recovery_file_name) > 255
       OR pg_catalog.strpos(p_recovery_file_name, '/') > 0
       OR pg_catalog.strpos(p_recovery_file_name, pg_catalog.chr(92)) > 0
       OR p_request_manifest IS NULL
       OR jsonb_typeof(p_request_manifest) IS DISTINCT FROM 'object'
       OR pg_catalog.octet_length(p_request_manifest::text) > 10485760
       OR jsonb_typeof(p_request_manifest->'expected_rows') IS DISTINCT FROM 'array'
       OR jsonb_array_length(p_request_manifest->'expected_rows') < 1
       OR jsonb_array_length(p_request_manifest->'expected_rows') > 10000
       OR jsonb_typeof(p_request_manifest->'candidates') IS DISTINCT FROM 'array'
       OR jsonb_array_length(p_request_manifest->'candidates') > 10000
       OR jsonb_typeof(p_request_manifest->'validation_errors') IS DISTINCT FROM 'array'
    THEN
        RAISE EXCEPTION 'Invalid recovery request' USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.create')
       OR NOT private.has_permission(p_supermarket_id, 'imports.read')
    THEN
        RAISE EXCEPTION 'Not authorized to recover imports for this branch'
            USING ERRCODE = '42501';
    END IF;

    -- Serialize all claims for an original import, including terminal attempts.
    SELECT i.*
      INTO v_original
      FROM public.csv_imports i
     WHERE i.id = p_original_import_id
       AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND OR v_original.uploaded_by IS DISTINCT FROM v_actor THEN
        RAISE EXCEPTION 'Original import is not eligible for recovery'
            USING ERRCODE = '42501';
    END IF;

    IF p_request_manifest->>'original_import_id' IS DISTINCT FROM p_original_import_id::text
       OR p_request_manifest->>'branch_id' IS DISTINCT FROM p_supermarket_id::text
       OR p_request_manifest->>'import_type' IS DISTINCT FROM v_original.import_type THEN
        RAISE EXCEPTION 'Recovery manifest does not match the original import'
            USING ERRCODE = '22023';
    END IF;

    -- The server, not the client, derives the durable request identity.
    v_request_key := pg_catalog.encode(
        extensions.digest(pg_catalog.convert_to(p_request_manifest::text, 'UTF8'), 'sha256'),
        'hex'
    );

    SELECT pg_catalog.count(*)
      INTO v_existing_count
      FROM public.csv_import_recovery_attempts a
     WHERE a.original_import_id = p_original_import_id
       AND a.supermarket_id = p_supermarket_id;

    IF v_existing_count > 0 THEN
        IF v_existing_count <> 1 THEN
            RAISE EXCEPTION 'Original import has ambiguous legacy recovery attempts'
                USING ERRCODE = '55000';
        END IF;

        SELECT a.*
          INTO v_existing
          FROM public.csv_import_recovery_attempts a
         WHERE a.original_import_id = p_original_import_id
           AND a.supermarket_id = p_supermarket_id
         ORDER BY a.created_at DESC, a.id DESC
         LIMIT 1
         FOR UPDATE;

        IF v_existing.request_key IS NULL THEN
            RAISE EXCEPTION 'Legacy recovery attempt has no idempotency key'
                USING ERRCODE = '55000';
        END IF;

        IF v_existing.request_key IS DISTINCT FROM v_request_key
           OR v_existing.request_manifest IS DISTINCT FROM p_request_manifest THEN
            RAISE EXCEPTION 'A different recovery request already owns this original import'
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
         WHERE r.import_id = v_existing.recovery_import_id
           AND r.supermarket_id = p_supermarket_id;

        RETURN pg_catalog.jsonb_build_object(
            'accepted', true,
            'idempotent', true,
            'status', v_existing.status,
            'recovery_attempt_id', v_existing.id,
            'recovery_import_id', v_existing.recovery_import_id,
            'committed', v_committed,
            'rejected', v_rejected,
            'unknown', v_unknown,
            'unresolved', v_unresolved
        );
    END IF;

    IF v_original.status NOT IN ('partial', 'failed') THEN
        RAISE EXCEPTION 'Original import is not eligible for recovery'
            USING ERRCODE = '42501';
    END IF;

    SELECT pg_catalog.count(*)
      INTO v_committed
      FROM public.csv_import_rows r
     WHERE r.import_id = p_original_import_id
       AND r.supermarket_id = p_supermarket_id
       AND r.status = 'committed';

    IF v_committed = 0
       OR EXISTS (
            SELECT 1
              FROM public.csv_import_rows r
             WHERE r.import_id = p_original_import_id
               AND r.supermarket_id = p_supermarket_id
               AND r.status IN ('processing', 'unknown')
       )
       OR EXISTS (
            SELECT 1
              FROM public.csv_import_rows r
             WHERE r.import_id = p_original_import_id
               AND r.supermarket_id = p_supermarket_id
               AND r.status = 'committed'
               AND (
                    r.row_fingerprint IS NULL
                    OR r.fingerprint_key_version IS NULL
                    OR r.fingerprint_occurrence IS NULL
               )
       )
       OR NOT EXISTS (
            SELECT 1
              FROM public.csv_import_rows r
             WHERE r.import_id = p_original_import_id
               AND r.supermarket_id = p_supermarket_id
               AND r.status IN ('pending', 'rejected')
       )
    THEN
        RAISE EXCEPTION 'Original import lacks safe row-level recovery evidence'
            USING ERRCODE = '55000';
    END IF;

    INSERT INTO public.csv_imports (
        supermarket_id, uploaded_by, file_name, import_type, status,
        rows_processed, rows_failed, coverage_start, coverage_end
    )
    VALUES (
        p_supermarket_id, v_actor,
        pg_catalog.btrim(p_recovery_file_name),
        v_original.import_type, 'pending', 0, 0,
        v_original.coverage_start, v_original.coverage_end
    )
    RETURNING id INTO v_recovery_import_id;

    INSERT INTO public.csv_import_recovery_attempts (
        original_import_id, recovery_import_id, supermarket_id,
        status, created_by, request_key, request_manifest
    )
    VALUES (
        p_original_import_id, v_recovery_import_id, p_supermarket_id,
        'processing', v_actor, v_request_key, p_request_manifest
    )
    RETURNING id INTO v_attempt_id;

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'idempotent', false,
        'status', 'processing',
        'recovery_attempt_id', v_attempt_id,
        'recovery_import_id', v_recovery_import_id,
        'committed', 0,
        'rejected', 0,
        'unknown', 0,
        'unresolved', 0
    );
END;
$function$;

CREATE OR REPLACE FUNCTION public.pri_claim_csv_import_recovery(
    p_original_import_id bigint,
    p_supermarket_id bigint,
    p_recovery_file_name text,
    p_request_manifest jsonb
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_claim_csv_import_recovery(
        p_original_import_id, p_supermarket_id, p_recovery_file_name, p_request_manifest
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb)
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb)
    FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb)
    TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb)
    TO authenticated, service_role;

COMMENT ON COLUMN public.csv_import_recovery_attempts.request_key IS
    'Server-derived SHA-256 key and canonical JSONB manifest of the corrected recovery request; retries return the same durable attempt and cannot create another replay.';

COMMENT ON FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb) IS
    'Idempotent authenticated claim: serializes by original import, returns the existing durable attempt for the same canonical request manifest, and rejects different or legacy ambiguous retries.';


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
    v_attempt public.csv_import_recovery_attempts%ROWTYPE;
BEGIN
    SELECT a.* INTO v_attempt
      FROM public.csv_import_recovery_attempts a
     WHERE a.recovery_import_id = p_recovery_import_id
       AND a.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_attempt.created_by IS DISTINCT FROM auth.uid()
       OR v_attempt.status NOT IN ('claimed', 'processing') THEN
        RAISE EXCEPTION 'Recovery attempt is not available for matching'
            USING ERRCODE = '55000';
    END IF;

    IF v_attempt.request_manifest IS NULL
       OR p_candidates IS DISTINCT FROM v_attempt.request_manifest->'candidates' THEN
        RAISE EXCEPTION 'Recovery candidates do not match the claimed request manifest'
            USING ERRCODE = '22023';
    END IF;

    SELECT i.import_type INTO v_type
      FROM public.csv_imports i
     WHERE i.id = v_attempt.original_import_id
       AND i.supermarket_id = p_supermarket_id;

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
    v_manifest_rows integer[];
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

    SELECT pg_catalog.array_agg(source.value::integer ORDER BY source.ordinality)
      INTO v_manifest_rows
      FROM jsonb_array_elements_text(v_attempt.request_manifest->'expected_rows')
           WITH ORDINALITY AS source(value, ordinality);

    IF v_manifest_rows IS NULL
       OR p_expected_source_rows IS DISTINCT FROM v_manifest_rows THEN
        RAISE EXCEPTION 'Expected source rows do not match the claimed request manifest'
            USING ERRCODE = '22023';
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
           rows_failed = v_rejected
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



REVOKE ALL ON FUNCTION private.pri_match_inventory_recovery_rows(bigint,bigint,jsonb)
    FROM authenticated, service_role;
REVOKE ALL ON FUNCTION private.pri_match_csv_import_recovery_rows_non_inventory(bigint,bigint,jsonb)
    FROM authenticated;

COMMIT;

            AND request_key = pg_catalog.encode(
                extensions.digest(
                    pg_catalog.convert_to(request_manifest::text, 'UTF8'),
                    'sha256'
                ),
                'hex'
            )
        )
    );

ALTER TABLE public.csv_import_recovery_attempts
    ADD CONSTRAINT csv_import_recovery_attempts_request_manifest_check
    CHECK (
        request_manifest IS NULL
        OR (
            jsonb_typeof(request_manifest) = 'object'
            AND pg_catalog.octet_length(request_manifest::text) <= 10485760
        )
    );
CREATE UNIQUE INDEX csv_import_recovery_attempts_request_key_unique
    ON public.csv_import_recovery_attempts (original_import_id, request_key)
    WHERE request_key IS NOT NULL;

DROP FUNCTION public.pri_claim_csv_import_recovery(bigint,bigint,text);
DROP FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text);

CREATE OR REPLACE FUNCTION private.pri_claim_csv_import_recovery(
    p_original_import_id bigint,
    p_supermarket_id bigint,
    p_recovery_file_name text,
    p_request_manifest jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_actor uuid := auth.uid();
    v_original public.csv_imports%ROWTYPE;
    v_existing public.csv_import_recovery_attempts%ROWTYPE;
    v_existing_count bigint;
    v_recovery_import_id bigint;
    v_attempt_id bigint;
    v_committed bigint;
    v_rejected bigint;
    v_unknown bigint;
    v_unresolved bigint;
    v_total bigint;
    v_request_key text;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'Authentication required' USING ERRCODE = '42501';
    END IF;

    IF p_original_import_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_recovery_file_name IS NULL
       OR pg_catalog.length(pg_catalog.btrim(p_recovery_file_name)) = 0
       OR pg_catalog.length(p_recovery_file_name) > 255
       OR pg_catalog.strpos(p_recovery_file_name, '/') > 0
       OR pg_catalog.strpos(p_recovery_file_name, pg_catalog.chr(92)) > 0
       OR p_request_manifest IS NULL
       OR jsonb_typeof(p_request_manifest) IS DISTINCT FROM 'object'
       OR pg_catalog.octet_length(p_request_manifest::text) > 10485760
       OR jsonb_typeof(p_request_manifest->'expected_rows') IS DISTINCT FROM 'array'
       OR jsonb_array_length(p_request_manifest->'expected_rows') < 1
       OR jsonb_array_length(p_request_manifest->'expected_rows') > 10000
       OR jsonb_typeof(p_request_manifest->'candidates') IS DISTINCT FROM 'array'
       OR jsonb_array_length(p_request_manifest->'candidates') > 10000
       OR jsonb_typeof(p_request_manifest->'validation_errors') IS DISTINCT FROM 'array'
    THEN
        RAISE EXCEPTION 'Invalid recovery request' USING ERRCODE = '22023';
    END IF;

    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'imports.create')
       OR NOT private.has_permission(p_supermarket_id, 'imports.read')
    THEN
        RAISE EXCEPTION 'Not authorized to recover imports for this branch'
            USING ERRCODE = '42501';
    END IF;

    -- Serialize all claims for an original import, including terminal attempts.
    SELECT i.*
      INTO v_original
      FROM public.csv_imports i
     WHERE i.id = p_original_import_id
       AND i.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND OR v_original.uploaded_by IS DISTINCT FROM v_actor THEN
        RAISE EXCEPTION 'Original import is not eligible for recovery'
            USING ERRCODE = '42501';
    END IF;

    IF p_request_manifest->>'original_import_id' IS DISTINCT FROM p_original_import_id::text
       OR p_request_manifest->>'branch_id' IS DISTINCT FROM p_supermarket_id::text
       OR p_request_manifest->>'import_type' IS DISTINCT FROM v_original.import_type THEN
        RAISE EXCEPTION 'Recovery manifest does not match the original import'
            USING ERRCODE = '22023';
    END IF;

    -- The server, not the client, derives the durable request identity.
    v_request_key := pg_catalog.encode(
        extensions.digest(pg_catalog.convert_to(p_request_manifest::text, 'UTF8'), 'sha256'),
        'hex'
    );

    SELECT pg_catalog.count(*)
      INTO v_existing_count
      FROM public.csv_import_recovery_attempts a
     WHERE a.original_import_id = p_original_import_id
       AND a.supermarket_id = p_supermarket_id;

    IF v_existing_count > 0 THEN
        IF v_existing_count <> 1 THEN
            RAISE EXCEPTION 'Original import has ambiguous legacy recovery attempts'
                USING ERRCODE = '55000';
        END IF;

        SELECT a.*
          INTO v_existing
          FROM public.csv_import_recovery_attempts a
         WHERE a.original_import_id = p_original_import_id
           AND a.supermarket_id = p_supermarket_id
         ORDER BY a.created_at DESC, a.id DESC
         LIMIT 1
         FOR UPDATE;

        IF v_existing.request_key IS NULL THEN
            RAISE EXCEPTION 'Legacy recovery attempt has no idempotency key'
                USING ERRCODE = '55000';
        END IF;

        IF v_existing.request_key IS DISTINCT FROM v_request_key
           OR v_existing.request_manifest IS DISTINCT FROM p_request_manifest THEN
            RAISE EXCEPTION 'A different recovery request already owns this original import'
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
         WHERE r.import_id = v_existing.recovery_import_id
           AND r.supermarket_id = p_supermarket_id;

        RETURN pg_catalog.jsonb_build_object(
            'accepted', true,
            'idempotent', true,
            'status', v_existing.status,
            'recovery_attempt_id', v_existing.id,
            'recovery_import_id', v_existing.recovery_import_id,
            'committed', v_committed,
            'rejected', v_rejected,
            'unknown', v_unknown,
            'unresolved', v_unresolved
        );
    END IF;

    IF v_original.status NOT IN ('partial', 'failed') THEN
        RAISE EXCEPTION 'Original import is not eligible for recovery'
            USING ERRCODE = '42501';
    END IF;

    SELECT pg_catalog.count(*)
      INTO v_committed
      FROM public.csv_import_rows r
     WHERE r.import_id = p_original_import_id
       AND r.supermarket_id = p_supermarket_id
       AND r.status = 'committed';

    IF v_committed = 0
       OR EXISTS (
            SELECT 1
              FROM public.csv_import_rows r
             WHERE r.import_id = p_original_import_id
               AND r.supermarket_id = p_supermarket_id
               AND r.status IN ('processing', 'unknown')
       )
       OR EXISTS (
            SELECT 1
              FROM public.csv_import_rows r
             WHERE r.import_id = p_original_import_id
               AND r.supermarket_id = p_supermarket_id
               AND r.status = 'committed'
               AND (
                    r.row_fingerprint IS NULL
                    OR r.fingerprint_key_version IS NULL
                    OR r.fingerprint_occurrence IS NULL
               )
       )
       OR NOT EXISTS (
            SELECT 1
              FROM public.csv_import_rows r
             WHERE r.import_id = p_original_import_id
               AND r.supermarket_id = p_supermarket_id
               AND r.status IN ('pending', 'rejected')
       )
    THEN
        RAISE EXCEPTION 'Original import lacks safe row-level recovery evidence'
            USING ERRCODE = '55000';
    END IF;

    INSERT INTO public.csv_imports (
        supermarket_id, uploaded_by, file_name, import_type, status,
        rows_processed, rows_failed, coverage_start, coverage_end
    )
    VALUES (
        p_supermarket_id, v_actor,
        pg_catalog.btrim(p_recovery_file_name),
        v_original.import_type, 'pending', 0, 0,
        v_original.coverage_start, v_original.coverage_end
    )
    RETURNING id INTO v_recovery_import_id;

    INSERT INTO public.csv_import_recovery_attempts (
        original_import_id, recovery_import_id, supermarket_id,
        status, created_by, request_key, request_manifest
    )
    VALUES (
        p_original_import_id, v_recovery_import_id, p_supermarket_id,
        'processing', v_actor, v_request_key, p_request_manifest
    )
    RETURNING id INTO v_attempt_id;

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'idempotent', false,
        'status', 'processing',
        'recovery_attempt_id', v_attempt_id,
        'recovery_import_id', v_recovery_import_id,
        'committed', 0,
        'rejected', 0,
        'unknown', 0,
        'unresolved', 0
    );
END;
$function$;

CREATE OR REPLACE FUNCTION public.pri_claim_csv_import_recovery(
    p_original_import_id bigint,
    p_supermarket_id bigint,
    p_recovery_file_name text,
    p_request_manifest jsonb
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_claim_csv_import_recovery(
        p_original_import_id, p_supermarket_id, p_recovery_file_name, p_request_manifest
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb)
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb)
    FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb)
    TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb)
    TO authenticated, service_role;

COMMENT ON COLUMN public.csv_import_recovery_attempts.request_key IS
    'Server-derived SHA-256 key and canonical JSONB manifest of the corrected recovery request; retries return the same durable attempt and cannot create another replay.';

COMMENT ON FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb) IS
    'Idempotent authenticated claim: serializes by original import, returns the existing durable attempt for the same canonical request manifest, and rejects different or legacy ambiguous retries.';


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
    v_attempt public.csv_import_recovery_attempts%ROWTYPE;
BEGIN
    SELECT a.* INTO v_attempt
      FROM public.csv_import_recovery_attempts a
     WHERE a.recovery_import_id = p_recovery_import_id
       AND a.supermarket_id = p_supermarket_id
     FOR UPDATE;

    IF NOT FOUND
       OR v_attempt.created_by IS DISTINCT FROM auth.uid()
       OR v_attempt.status NOT IN ('claimed', 'processing') THEN
        RAISE EXCEPTION 'Recovery attempt is not available for matching'
            USING ERRCODE = '55000';
    END IF;

    IF v_attempt.request_manifest IS NULL
       OR p_candidates IS DISTINCT FROM v_attempt.request_manifest->'candidates' THEN
        RAISE EXCEPTION 'Recovery candidates do not match the claimed request manifest'
            USING ERRCODE = '22023';
    END IF;

    SELECT i.import_type INTO v_type
      FROM public.csv_imports i
     WHERE i.id = v_attempt.original_import_id
       AND i.supermarket_id = p_supermarket_id;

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
    v_manifest_rows integer[];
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

    SELECT pg_catalog.array_agg(source.value::integer ORDER BY source.ordinality)
      INTO v_manifest_rows
      FROM jsonb_array_elements_text(v_attempt.request_manifest->'expected_rows')
           WITH ORDINALITY AS source(value, ordinality);

    IF v_manifest_rows IS NULL
       OR p_expected_source_rows IS DISTINCT FROM v_manifest_rows THEN
        RAISE EXCEPTION 'Expected source rows do not match the claimed request manifest'
            USING ERRCODE = '22023';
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
           rows_failed = v_rejected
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



REVOKE ALL ON FUNCTION private.pri_match_inventory_recovery_rows(bigint,bigint,jsonb)
    FROM authenticated, service_role;
REVOKE ALL ON FUNCTION private.pri_match_csv_import_recovery_rows_non_inventory(bigint,bigint,jsonb)
    FROM authenticated;

COMMIT;
