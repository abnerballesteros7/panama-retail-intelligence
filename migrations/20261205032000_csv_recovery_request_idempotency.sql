BEGIN;

ALTER TABLE public.csv_import_recovery_attempts
    ADD COLUMN request_key text;

ALTER TABLE public.csv_import_recovery_attempts
    ADD CONSTRAINT csv_import_recovery_attempts_request_key_check
    CHECK (request_key IS NULL OR request_key ~ '^[a-f0-9]{64}$');

CREATE UNIQUE INDEX csv_import_recovery_attempts_request_key_unique
    ON public.csv_import_recovery_attempts (original_import_id, request_key)
    WHERE request_key IS NOT NULL;

DROP FUNCTION public.pri_claim_csv_import_recovery(bigint,bigint,text);
DROP FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text);

CREATE OR REPLACE FUNCTION private.pri_claim_csv_import_recovery(
    p_original_import_id bigint,
    p_supermarket_id bigint,
    p_recovery_file_name text,
    p_request_key text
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
       OR p_request_key IS NULL
       OR p_request_key !~ '^[a-f0-9]{64}$'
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

        IF v_existing.request_key IS DISTINCT FROM p_request_key THEN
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
        status, created_by, request_key
    )
    VALUES (
        p_original_import_id, v_recovery_import_id, p_supermarket_id,
        'claimed', v_actor, p_request_key
    )
    RETURNING id INTO v_attempt_id;

    RETURN pg_catalog.jsonb_build_object(
        'accepted', true,
        'idempotent', false,
        'status', 'claimed',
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
    p_request_key text
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_claim_csv_import_recovery(
        p_original_import_id, p_supermarket_id, p_recovery_file_name, p_request_key
    );
$function$;

REVOKE ALL ON FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text,text)
    FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_claim_csv_import_recovery(bigint,bigint,text,text)
    FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text,text)
    TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_claim_csv_import_recovery(bigint,bigint,text,text)
    TO authenticated, service_role;

COMMENT ON COLUMN public.csv_import_recovery_attempts.request_key IS
    'SHA-256 key of the canonical corrected recovery payload; retries return the same durable attempt and cannot create another replay.';

COMMENT ON FUNCTION private.pri_claim_csv_import_recovery(bigint,bigint,text,text) IS
    'Idempotent authenticated claim: serializes by original import, returns the existing durable attempt for the same request key, and rejects different or legacy ambiguous retries.';

COMMIT;
