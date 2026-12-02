-- Stage 7.26: authenticated, tenant-scoped persistence for evaluation artifacts.
-- The public RPC is SECURITY INVOKER; only its private implementation can insert.
-- Organization and actor identifiers are derived from the authenticated database context.

BEGIN;

INSERT INTO public.permissions (permission_key, description)
VALUES (
    'intelligence.evaluations.write',
    'Guardar artefactos de evaluaciones de inteligencia en sucursales autorizadas'
)
ON CONFLICT (permission_key)
DO UPDATE SET description = EXCLUDED.description;

INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p
  ON p.permission_key = 'intelligence.evaluations.write'
WHERE r.is_system IS TRUE
  AND r.slug IN ('owner', 'manager', 'analyst')
ON CONFLICT DO NOTHING;

-- Extend the existing role-creation trigger without adding another trigger.
CREATE OR REPLACE FUNCTION private.grant_intelligence_evaluation_read()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
BEGIN
    IF NEW.is_system IS TRUE
       AND NEW.slug IN ('owner', 'manager', 'analyst') THEN
        INSERT INTO public.role_permissions (role_id, permission_id)
        SELECT NEW.id, p.id
          FROM public.permissions p
         WHERE p.permission_key IN (
             'intelligence.evaluations.read',
             'intelligence.evaluations.write'
         )
        ON CONFLICT DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION private.grant_intelligence_evaluation_read()
FROM PUBLIC, anon, authenticated;

CREATE UNIQUE INDEX intelligence_evaluation_artifacts_branch_fingerprint_uidx
    ON public.intelligence_evaluation_artifacts
       (supermarket_id, artifact_fingerprint);

-- Keep the evaluated product queryable and enforce that it belongs to the same branch.
-- Nullable only to preserve compatibility with any legacy service-role artifacts.
ALTER TABLE public.intelligence_evaluation_artifacts
    ADD COLUMN product_id bigint;

ALTER TABLE public.intelligence_evaluation_artifacts
    ADD CONSTRAINT intelligence_evaluation_artifacts_product_fk
    FOREIGN KEY (supermarket_id, product_id)
    REFERENCES public.products (supermarket_id, id)
    ON DELETE RESTRICT;

CREATE INDEX intelligence_evaluation_artifacts_branch_product_created_idx
    ON public.intelligence_evaluation_artifacts
       (supermarket_id, product_id, created_at DESC, id DESC);

CREATE FUNCTION private.persist_intelligence_evaluation_artifact(
    p_supermarket_id bigint,
    p_product_id bigint,
    p_artifact jsonb,
    p_selected_model text,
    p_horizon_days integer,
    p_metrics jsonb
)
RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
DECLARE
    v_actor uuid := (SELECT auth.uid());
    v_organization_id bigint;
    v_artifact_id bigint;
    v_existing_payload jsonb;
    v_existing_product_id bigint;
    v_existing_metrics jsonb;
    v_existing_model text;
    v_existing_horizon integer;
    v_source_revision text;
    v_dependency_lock_sha256 text;
    v_runtime_python text;
    v_container_image_digest text;
    v_provenance_status text;
    v_expected_missing jsonb;
BEGIN
    -- Super Admin is intentionally excluded from customer analytical data,
    -- matching the existing evaluation-artifact read policy.
    IF v_actor IS NULL
       OR private.is_super_admin()
       OR p_supermarket_id IS NULL
       OR NOT COALESCE(
           private.can_access_supermarket(p_supermarket_id), false
       )
       OR NOT COALESCE(
           private.has_permission(
               p_supermarket_id, 'intelligence.evaluations.write'
           ), false
       ) THEN
        RAISE EXCEPTION 'Not authorized to persist evaluation artifacts for this branch'
            USING ERRCODE = '42501';
    END IF;

    SELECT s.organization_id
      INTO v_organization_id
      FROM public."Supermarkets" s
     WHERE s.id = p_supermarket_id
       AND s.is_active IS TRUE;

    IF v_organization_id IS NULL THEN
        RAISE EXCEPTION 'The requested branch is unavailable'
            USING ERRCODE = '42501';
    END IF;

    IF p_product_id IS NULL
       OR NOT EXISTS (
           SELECT 1
             FROM public.products p
            WHERE p.id = p_product_id
              AND p.supermarket_id = p_supermarket_id
       ) THEN
        RAISE EXCEPTION 'The product does not belong to the authorized branch'
            USING ERRCODE = '23503';
    END IF;

    IF p_selected_model IS NULL
       OR p_selected_model NOT IN (
           'seasonal_naive_7',
           'moving_average_7',
           'naive_last',
           'linear_trend_28'
       )
       OR p_horizon_days IS NULL
       OR p_horizon_days NOT IN (7, 14) THEN
        RAISE EXCEPTION 'Invalid forecast evaluation model or horizon'
            USING ERRCODE = '22023';
    END IF;

    IF p_artifact IS NULL
       OR jsonb_typeof(p_artifact) IS DISTINCT FROM 'object'
       OR octet_length(p_artifact::text) > 16384
       OR p_artifact->>'schema' IS DISTINCT FROM 'pri_forecast_evaluation_artifact_v1'
       OR p_artifact->>'identifier_trust'
            IS DISTINCT FROM 'caller_supplied_not_independently_verified'
       OR COALESCE(p_artifact->>'provenance_status', '')
            NOT IN ('partial', 'complete')
       OR jsonb_typeof(p_artifact->'execution_provenance')
            IS DISTINCT FROM 'object'
       OR jsonb_typeof(p_artifact->'artifact_fingerprint')
            IS DISTINCT FROM 'object'
       OR p_artifact->'artifact_fingerprint'->>'algorithm'
            IS DISTINCT FROM 'sha256'
       OR p_artifact->'artifact_fingerprint'->>'canonicalization'
            IS DISTINCT FROM 'pri_forecast_evaluation_artifact_v1'
       OR COALESCE(p_artifact->>'dataset_fingerprint', '')
            !~ '^[0-9a-f]{64}$'
       OR COALESCE(p_artifact->>'evaluation_fingerprint', '')
            !~ '^[0-9a-f]{64}$'
       OR COALESCE(p_artifact->>'result_fingerprint', '')
            !~ '^[0-9a-f]{64}$'
       OR COALESCE(p_artifact->'artifact_fingerprint'->>'value', '')
            !~ '^[0-9a-f]{64}$'
       OR jsonb_typeof(p_artifact->'missing_provenance_fields')
            IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'Invalid evaluation artifact envelope'
            USING ERRCODE = '22023';
    END IF;

    IF (p_artifact - ARRAY[
            'schema', 'dataset_fingerprint', 'evaluation_fingerprint',
            'result_fingerprint', 'execution_provenance', 'provenance_status',
            'missing_provenance_fields', 'identifier_trust', 'artifact_fingerprint'
        ]::text[]) <> '{}'::jsonb THEN
        RAISE EXCEPTION 'Unexpected evaluation artifact envelope fields'
            USING ERRCODE = '22023';
    END IF;

    IF NOT ((p_artifact->'execution_provenance') ?& ARRAY[
            'source_revision', 'dependency_lock_sha256',
            'runtime_python', 'container_image_digest'
        ])
       OR ((p_artifact->'execution_provenance') - ARRAY[
            'source_revision', 'dependency_lock_sha256',
            'runtime_python', 'container_image_digest'
        ]::text[]) <> '{}'::jsonb
       OR jsonb_array_length(p_artifact->'missing_provenance_fields') > 4
       OR EXISTS (
           SELECT 1
           FROM jsonb_array_elements_text(
               p_artifact->'missing_provenance_fields'
           ) AS missing(field_name)
           WHERE missing.field_name NOT IN (
               'source_revision',
               'dependency_lock_sha256',
               'runtime_python',
               'container_image_digest'
           )
       ) THEN
        RAISE EXCEPTION 'Invalid evaluation provenance field set'
            USING ERRCODE = '22023';
    END IF;

    v_source_revision := COALESCE(
        p_artifact #>> '{execution_provenance,source_revision}', 'unknown'
    );
    v_dependency_lock_sha256 := COALESCE(
        p_artifact #>> '{execution_provenance,dependency_lock_sha256}', 'unknown'
    );
    v_runtime_python := COALESCE(
        p_artifact #>> '{execution_provenance,runtime_python}', 'unknown'
    );
    v_container_image_digest := COALESCE(
        p_artifact #>> '{execution_provenance,container_image_digest}', 'unknown'
    );
    v_provenance_status := p_artifact->>'provenance_status';

    IF (v_source_revision <> 'unknown'
        AND v_source_revision !~ '^(?:[0-9a-f]{40}|[0-9a-f]{64})$')
       OR (v_dependency_lock_sha256 <> 'unknown'
        AND v_dependency_lock_sha256 !~ '^[0-9a-f]{64}$')
       OR (v_runtime_python <> 'unknown'
        AND v_runtime_python !~ '^[0-9]+\.[0-9]+\.[0-9]+$')
       OR (v_container_image_digest <> 'unknown'
        AND v_container_image_digest !~ '^sha256:[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'Invalid execution provenance identifier'
            USING ERRCODE = '22023';
    END IF;

    SELECT COALESCE(jsonb_agg(item.field_name ORDER BY item.ordinal), '[]'::jsonb)
      INTO v_expected_missing
      FROM (
          VALUES
              (1, 'source_revision'::text, v_source_revision),
              (2, 'dependency_lock_sha256'::text, v_dependency_lock_sha256),
              (3, 'runtime_python'::text, v_runtime_python),
              (4, 'container_image_digest'::text, v_container_image_digest)
      ) AS item(ordinal, field_name, field_value)
     WHERE item.field_value = 'unknown';

    IF p_artifact->'missing_provenance_fields' IS DISTINCT FROM v_expected_missing
       OR (v_provenance_status = 'complete'
           AND jsonb_array_length(v_expected_missing) <> 0)
       OR (v_provenance_status = 'partial'
           AND jsonb_array_length(v_expected_missing) = 0) THEN
        RAISE EXCEPTION 'Evaluation provenance status does not match its identifiers'
            USING ERRCODE = '22023';
    END IF;

    IF p_metrics IS NULL
       OR jsonb_typeof(p_metrics) IS DISTINCT FROM 'object'
       OR octet_length(p_metrics::text) > 2048
       OR NOT (p_metrics ?& ARRAY[
           'mae', 'wape', 'bias_units_per_day', 'bias_pct', 'observations'
       ])
       OR COALESCE(p_metrics->>'mae', '') !~ '^(0|[1-9][0-9]*)(\.[0-9]+)?$'
       OR COALESCE(p_metrics->>'bias_units_per_day', '')
            !~ '^-?(0|[1-9][0-9]*)(\.[0-9]+)?$'
       OR COALESCE(p_metrics->>'observations', '') !~ '^[1-9][0-9]*$'
       OR (
           p_metrics->'wape' <> 'null'::jsonb
           AND COALESCE(p_metrics->>'wape', '')
                !~ '^(0|[1-9][0-9]*)(\.[0-9]+)?$'
       )
       OR (
           p_metrics->'bias_pct' <> 'null'::jsonb
           AND COALESCE(p_metrics->>'bias_pct', '')
                !~ '^-?(0|[1-9][0-9]*)(\.[0-9]+)?$'
       ) THEN
        RAISE EXCEPTION 'Invalid selected-model evaluation metrics'
            USING ERRCODE = '22023';
    END IF;

    IF (p_metrics - ARRAY[
            'mae', 'wape', 'bias_units_per_day', 'bias_pct', 'observations'
        ]::text[]) <> '{}'::jsonb THEN
        RAISE EXCEPTION 'Unexpected evaluation metric fields'
            USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.intelligence_evaluation_artifacts (
        organization_id,
        supermarket_id,
        product_id,
        artifact_schema,
        dataset_fingerprint,
        evaluation_fingerprint,
        result_fingerprint,
        artifact_fingerprint,
        selected_model,
        horizon_days,
        metrics,
        artifact_payload,
        provenance_status,
        identifier_trust,
        source_revision,
        dependency_lock_sha256,
        runtime_python,
        container_image_digest,
        created_by
    )
    VALUES (
        v_organization_id,
        p_supermarket_id,
        p_product_id,
        p_artifact->>'schema',
        p_artifact->>'dataset_fingerprint',
        p_artifact->>'evaluation_fingerprint',
        p_artifact->>'result_fingerprint',
        p_artifact->'artifact_fingerprint'->>'value',
        p_selected_model,
        p_horizon_days,
        p_metrics,
        p_artifact,
        v_provenance_status,
        p_artifact->>'identifier_trust',
        v_source_revision,
        v_dependency_lock_sha256,
        v_runtime_python,
        v_container_image_digest,
        v_actor
    )
    ON CONFLICT (supermarket_id, artifact_fingerprint) DO NOTHING
    RETURNING id INTO v_artifact_id;

    IF v_artifact_id IS NULL THEN
        SELECT
            a.id,
            a.artifact_payload,
            a.product_id,
            a.metrics,
            a.selected_model,
            a.horizon_days
        INTO
            v_artifact_id,
            v_existing_payload,
            v_existing_product_id,
            v_existing_metrics,
            v_existing_model,
            v_existing_horizon
        FROM public.intelligence_evaluation_artifacts a
        WHERE a.supermarket_id = p_supermarket_id
          AND a.artifact_fingerprint =
              p_artifact->'artifact_fingerprint'->>'value';

        IF v_existing_payload IS DISTINCT FROM p_artifact
           OR v_existing_product_id IS DISTINCT FROM p_product_id
           OR v_existing_metrics IS DISTINCT FROM p_metrics
           OR v_existing_model IS DISTINCT FROM p_selected_model
           OR v_existing_horizon IS DISTINCT FROM p_horizon_days THEN
            RAISE EXCEPTION 'Artifact fingerprint already exists with different content'
                USING ERRCODE = '23505';
        END IF;
    END IF;

    RETURN v_artifact_id;
END;
$$;

CREATE FUNCTION public.persist_intelligence_evaluation_artifact(
    p_supermarket_id bigint,
    p_product_id bigint,
    p_artifact jsonb,
    p_selected_model text,
    p_horizon_days integer,
    p_metrics jsonb
)
RETURNS bigint
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $$
    SELECT private.persist_intelligence_evaluation_artifact(
        p_supermarket_id,
        p_product_id,
        p_artifact,
        p_selected_model,
        p_horizon_days,
        p_metrics
    );
$$;

REVOKE ALL ON FUNCTION private.persist_intelligence_evaluation_artifact(
    bigint, bigint, jsonb, text, integer, jsonb
) FROM PUBLIC, anon;
GRANT USAGE ON SCHEMA private TO authenticated;
GRANT EXECUTE ON FUNCTION private.persist_intelligence_evaluation_artifact(
    bigint, bigint, jsonb, text, integer, jsonb
) TO authenticated;

REVOKE ALL ON FUNCTION public.persist_intelligence_evaluation_artifact(
    bigint, bigint, jsonb, text, integer, jsonb
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.persist_intelligence_evaluation_artifact(
    bigint, bigint, jsonb, text, integer, jsonb
) TO authenticated;

COMMIT;
