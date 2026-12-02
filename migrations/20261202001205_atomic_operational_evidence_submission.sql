-- Stage 7.7: atomic submission of validated operational evidence.
-- The function is SECURITY INVOKER so existing RLS policies remain in force.
-- All batch and normalized child inserts execute in one PostgREST transaction.

BEGIN;

CREATE FUNCTION public.submit_operational_evidence_batch(
    p_organization_id bigint,
    p_supermarket_id bigint,
    p_evidence_kind text,
    p_source_category text,
    p_source_reference text,
    p_original_filename text,
    p_content_sha256 text,
    p_byte_size bigint,
    p_coverage_start date,
    p_coverage_end date,
    p_calendar_rows jsonb,
    p_assortment_rows jsonb,
    p_supersedes_batch_id bigint DEFAULT NULL
)
RETURNS bigint
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path TO ''
AS $$
DECLARE
    v_actor uuid := (SELECT auth.uid());
    v_batch_id bigint;
    v_expected_days integer;
    v_product_count bigint;
    v_evidenced_product_count bigint;
BEGIN
    IF v_actor IS NULL
       OR private.is_super_admin()
       OR NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(
           p_supermarket_id, 'operational_evidence.submit'
       ) THEN
        RAISE EXCEPTION 'Not authorized to submit operational evidence for this branch'
            USING ERRCODE = '42501';
    END IF;

    IF p_organization_id IS NULL
       OR p_supermarket_id IS NULL
       OR p_evidence_kind IS NULL
       OR p_evidence_kind NOT IN ('branch_calendar', 'product_assortment')
       OR p_source_category IS NULL
       OR p_source_category NOT IN (
           'branch_manager_attestation', 'pos_calendar_export',
           'erp_calendar_export', 'supplier_catalog_export',
           'other_documented_source'
       )
       OR p_content_sha256 IS NULL
       OR p_content_sha256 !~ '^[0-9a-f]{64}$'
       OR p_byte_size IS NULL
       OR p_byte_size <= 0
       OR p_byte_size > 5242880
       OR p_coverage_start IS NULL
       OR p_coverage_end IS NULL
       OR p_coverage_end < p_coverage_start
       OR (p_coverage_end - p_coverage_start) > 36524 THEN
        RAISE EXCEPTION 'Invalid operational evidence batch metadata'
            USING ERRCODE = '23514';
    END IF;

    IF p_calendar_rows IS NULL
       OR jsonb_typeof(p_calendar_rows) <> 'array'
       OR p_assortment_rows IS NULL
       OR jsonb_typeof(p_assortment_rows) <> 'array' THEN
        RAISE EXCEPTION 'Evidence rows must be JSON arrays'
            USING ERRCODE = '22023';
    END IF;

    v_expected_days := (p_coverage_end - p_coverage_start) + 1;

    IF p_supersedes_batch_id IS NOT NULL AND NOT EXISTS (
        SELECT 1
        FROM public.operational_evidence_batches previous
        WHERE previous.id = p_supersedes_batch_id
          AND previous.organization_id = p_organization_id
          AND previous.supermarket_id = p_supermarket_id
          AND previous.evidence_kind = p_evidence_kind
          AND previous.status = 'approved'
    ) THEN
        RAISE EXCEPTION 'A correction must reference an approved batch in the same tenant, branch and evidence stream'
            USING ERRCODE = '23514';
    END IF;

    IF p_evidence_kind = 'branch_calendar' THEN
        IF jsonb_array_length(p_calendar_rows) <> v_expected_days
           OR jsonb_array_length(p_assortment_rows) <> 0 THEN
            RAISE EXCEPTION 'Calendar evidence must contain exactly one row per covered date'
                USING ERRCODE = '23514';
        END IF;

        IF EXISTS (
            SELECT 1
            FROM jsonb_to_recordset(p_calendar_rows) AS item(
                business_date date,
                operating_status text,
                source_reference text,
                source_row_number integer
            )
            WHERE item.business_date IS NULL
               OR item.business_date < p_coverage_start
               OR item.business_date > p_coverage_end
               OR item.operating_status NOT IN (
                   'expected_reporting_day', 'confirmed_closed'
               )
               OR item.source_reference IS NULL
               OR char_length(btrim(item.source_reference)) = 0
               OR item.source_row_number IS NOT NULL
                  AND item.source_row_number <= 0
        ) THEN
            RAISE EXCEPTION 'Calendar evidence contains an invalid or out-of-range row'
                USING ERRCODE = '23514';
        END IF;
    ELSE
        IF jsonb_array_length(p_assortment_rows) = 0
           OR jsonb_array_length(p_calendar_rows) <> 0 THEN
            RAISE EXCEPTION 'Assortment evidence requires product intervals only'
                USING ERRCODE = '23514';
        END IF;

        IF EXISTS (
            SELECT 1
            FROM jsonb_to_recordset(p_assortment_rows) AS item(
                product_id bigint,
                assortment_status text,
                effective_start date,
                effective_end date,
                source_reference text,
                source_row_number integer
            )
            WHERE item.product_id IS NULL
               OR item.assortment_status NOT IN ('assorted', 'not_assorted')
               OR item.effective_start IS NULL
               OR item.effective_end IS NULL
               OR item.effective_end < item.effective_start
               OR item.effective_start < p_coverage_start
               OR item.effective_end > p_coverage_end
               OR item.source_reference IS NULL
               OR char_length(btrim(item.source_reference)) = 0
               OR item.source_row_number IS NOT NULL
                  AND item.source_row_number <= 0
        ) THEN
            RAISE EXCEPTION 'Assortment evidence contains an invalid or out-of-range interval'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    INSERT INTO public.operational_evidence_batches (
        organization_id,
        supermarket_id,
        evidence_kind,
        source_category,
        source_reference,
        original_filename,
        content_sha256,
        byte_size,
        coverage_start,
        coverage_end,
        validator_version,
        supersedes_batch_id,
        submitted_by
    )
    VALUES (
        p_organization_id,
        p_supermarket_id,
        p_evidence_kind,
        btrim(p_source_category),
        NULLIF(btrim(COALESCE(p_source_reference, '')), ''),
        NULLIF(btrim(COALESCE(p_original_filename, '')), ''),
        p_content_sha256,
        p_byte_size,
        p_coverage_start,
        p_coverage_end,
        'pri-evidence-submission-v1',
        p_supersedes_batch_id,
        v_actor
    )
    RETURNING id INTO v_batch_id;

    IF p_evidence_kind = 'branch_calendar' THEN
        INSERT INTO public.branch_operating_calendar_evidence (
            organization_id,
            supermarket_id,
            batch_id,
            business_date,
            operating_status,
            source_reference,
            source_row_number
        )
        SELECT
            p_organization_id,
            p_supermarket_id,
            v_batch_id,
            item.business_date,
            item.operating_status,
            item.source_reference,
            item.source_row_number
        FROM jsonb_to_recordset(p_calendar_rows) AS item(
            business_date date,
            operating_status text,
            source_reference text,
            source_row_number integer
        );
    ELSE
        INSERT INTO public.branch_product_assortment_evidence (
            organization_id,
            supermarket_id,
            batch_id,
            product_id,
            assortment_status,
            effective_start,
            effective_end,
            source_reference,
            source_row_number
        )
        SELECT
            p_organization_id,
            p_supermarket_id,
            v_batch_id,
            item.product_id,
            item.assortment_status,
            item.effective_start,
            item.effective_end,
            item.source_reference,
            item.source_row_number
        FROM jsonb_to_recordset(p_assortment_rows) AS item(
            product_id bigint,
            assortment_status text,
            effective_start date,
            effective_end date,
            source_reference text,
            source_row_number integer
        );

        SELECT count(*)
          INTO v_product_count
          FROM public.products p
         WHERE p.supermarket_id = p_supermarket_id;

        SELECT count(DISTINCT e.product_id)
          INTO v_evidenced_product_count
          FROM public.branch_product_assortment_evidence e
         WHERE e.batch_id = v_batch_id;

        IF v_product_count = 0
           OR v_evidenced_product_count <> v_product_count
           OR EXISTS (
               SELECT 1
               FROM public.products p
               WHERE p.supermarket_id = p_supermarket_id
                 AND NOT EXISTS (
                     SELECT 1
                     FROM public.branch_product_assortment_evidence e
                     WHERE e.batch_id = v_batch_id
                       AND e.product_id = p.id
                 )
           ) THEN
            RAISE EXCEPTION 'Assortment evidence must cover every product in the selected branch catalog'
                USING ERRCODE = '23514';
        END IF;

        IF EXISTS (
            SELECT 1
            FROM (
                SELECT
                    e.product_id,
                    e.effective_start,
                    lag(e.effective_end) OVER (
                        PARTITION BY e.product_id ORDER BY e.effective_start
                    ) AS previous_end
                FROM public.branch_product_assortment_evidence e
                WHERE e.batch_id = v_batch_id
            ) ordered_intervals
            WHERE ordered_intervals.previous_end >= ordered_intervals.effective_start
        ) THEN
            RAISE EXCEPTION 'Assortment intervals must not overlap for a product'
                USING ERRCODE = '23514';
        END IF;

        IF EXISTS (
            SELECT 1
            FROM (
                SELECT
                    e.product_id,
                    min(e.effective_start) AS first_day,
                    max(e.effective_end) AS last_day,
                    sum((e.effective_end - e.effective_start) + 1) AS covered_days
                FROM public.branch_product_assortment_evidence e
                WHERE e.batch_id = v_batch_id
                GROUP BY e.product_id
            ) coverage
            WHERE coverage.first_day <> p_coverage_start
               OR coverage.last_day <> p_coverage_end
               OR coverage.covered_days <> v_expected_days
        ) THEN
            RAISE EXCEPTION 'Assortment intervals must continuously cover the declared period for every product'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    RETURN v_batch_id;
END;
$$;

REVOKE ALL ON FUNCTION public.submit_operational_evidence_batch(
    bigint, bigint, text, text, text, text, text, bigint, date, date, jsonb, jsonb, bigint
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.submit_operational_evidence_batch(
    bigint, bigint, text, text, text, text, text, bigint, date, date, jsonb, jsonb, bigint
) TO authenticated;

COMMIT;
