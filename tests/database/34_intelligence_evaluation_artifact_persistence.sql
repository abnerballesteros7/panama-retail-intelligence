BEGIN;

SELECT plan(12);

INSERT INTO auth.users (id, email)
VALUES
    ('98000000-0000-0000-0000-000000000001', 'eval.owner.a@example.test'),
    ('98000000-0000-0000-0000-000000000002', 'eval.owner.b@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (980001, 'Evaluation Tenant A', 'evaluation-tenant-a', true, 'free'),
    (980002, 'Evaluation Tenant B', 'evaluation-tenant-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('98000000-0000-0000-0000-000000000001', 'Evaluation Owner A', 'owner', true),
    ('98000000-0000-0000-0000-000000000002', 'Evaluation Owner B', 'owner', true)
ON CONFLICT (id) DO UPDATE
SET full_name = EXCLUDED.full_name,
    role = EXCLUDED.role,
    is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 980001, '98000000-0000-0000-0000-000000000001'::uuid, r.id, true
FROM public.roles r WHERE r.organization_id = 980001 AND r.slug = 'owner';

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 980002, '98000000-0000-0000-0000-000000000002'::uuid, r.id, true
FROM public.roles r WHERE r.organization_id = 980002 AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (980001, 980001, 'Evaluation Branch A', 'evaluation-branch-a', true),
    (980002, 980002, 'Evaluation Branch B', 'evaluation-branch-b', true);

SELECT ok(
    EXISTS (SELECT 1 FROM public.permissions
             WHERE permission_key = 'intelligence.evaluations.read'),
    'The evaluation-read permission exists'
);

SELECT ok(
    EXISTS (
        SELECT 1
          FROM public.role_permissions rp
          JOIN public.roles r ON r.id = rp.role_id
          JOIN public.permissions p ON p.id = rp.permission_id
         WHERE r.organization_id = 980001
           AND r.slug = 'owner'
           AND p.permission_key = 'intelligence.evaluations.read'
    ),
    'New system Owner roles receive evaluation-read permission'
);

SELECT ok(
    (SELECT relrowsecurity FROM pg_class
      WHERE oid = 'public.intelligence_evaluation_artifacts'::regclass),
    'RLS is enabled on evaluation artifacts'
);

SELECT ok(
    has_table_privilege('authenticated',
      'public.intelligence_evaluation_artifacts', 'SELECT')
    AND NOT has_table_privilege('authenticated',
      'public.intelligence_evaluation_artifacts', 'INSERT')
    AND NOT has_table_privilege('authenticated',
      'public.intelligence_evaluation_artifacts', 'UPDATE')
    AND NOT has_table_privilege('authenticated',
      'public.intelligence_evaluation_artifacts', 'DELETE'),
    'Authenticated users have read-only table grants'
);

SELECT ok(
    NOT has_table_privilege('anon',
      'public.intelligence_evaluation_artifacts', 'SELECT'),
    'Anonymous users cannot read evaluation artifacts'
);

SET LOCAL ROLE service_role;

INSERT INTO public.intelligence_evaluation_artifacts (
    organization_id, supermarket_id, artifact_schema,
    dataset_fingerprint, evaluation_fingerprint, result_fingerprint,
    artifact_fingerprint, selected_model, horizon_days, metrics,
    artifact_payload, provenance_status, identifier_trust, created_by
)
VALUES
(
    980001, 980001, 'pri_forecast_evaluation_artifact_v1',
    repeat('1',64), repeat('2',64), repeat('3',64), repeat('4',64),
    'seasonal_naive_7', 7, '{"mae":1.2,"wape":0.08}'::jsonb,
    jsonb_build_object(
        'schema','pri_forecast_evaluation_artifact_v1',
        'dataset_fingerprint',repeat('1',64),
        'evaluation_fingerprint',repeat('2',64),
        'result_fingerprint',repeat('3',64),
        'artifact_fingerprint',jsonb_build_object('value',repeat('4',64)),
        'provenance_status','partial',
        'identifier_trust','caller_supplied_not_independently_verified'
    ),
    'partial', 'caller_supplied_not_independently_verified',
    '98000000-0000-0000-0000-000000000001'
),
(
    980002, 980002, 'pri_forecast_evaluation_artifact_v1',
    repeat('5',64), repeat('6',64), repeat('7',64), repeat('8',64),
    'moving_average_7', 7, '{"mae":2.1}'::jsonb,
    jsonb_build_object(
        'schema','pri_forecast_evaluation_artifact_v1',
        'dataset_fingerprint',repeat('5',64),
        'evaluation_fingerprint',repeat('6',64),
        'result_fingerprint',repeat('7',64),
        'artifact_fingerprint',jsonb_build_object('value',repeat('8',64)),
        'provenance_status','partial',
        'identifier_trust','caller_supplied_not_independently_verified'
    ),
    'partial', 'caller_supplied_not_independently_verified',
    '98000000-0000-0000-0000-000000000002'
);

RESET ROLE;

SELECT is(
    (SELECT count(*) FROM public.intelligence_evaluation_artifacts),
    2::bigint,
    'Trusted service role can persist artifacts for separate tenants'
);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000001', true);

SELECT is(
    (SELECT count(*) FROM public.intelligence_evaluation_artifacts),
    1::bigint,
    'Tenant A can read its own evaluation artifact only'
);

SELECT is(
    (SELECT count(*) FROM public.intelligence_evaluation_artifacts
      WHERE supermarket_id = 980002),
    0::bigint,
    'Tenant A cannot read Tenant B evaluation artifacts'
);

SELECT throws_ok(
    $$INSERT INTO public.intelligence_evaluation_artifacts (
        organization_id, supermarket_id, artifact_schema,
        dataset_fingerprint, evaluation_fingerprint, result_fingerprint,
        artifact_fingerprint, selected_model, horizon_days, metrics,
        artifact_payload, provenance_status, identifier_trust
    ) VALUES (
        980001, 980001, 'pri_forecast_evaluation_artifact_v1',
        repeat('a',64), repeat('b',64), repeat('c',64), repeat('d',64),
        'naive_last', 7, '{}'::jsonb, '{}'::jsonb, 'partial',
        'caller_supplied_not_independently_verified'
    )$$,
    '42501', NULL,
    'Authenticated users cannot insert artifacts directly'
);

SELECT throws_ok(
    $$UPDATE public.intelligence_evaluation_artifacts
         SET selected_model = 'tampered'
       WHERE supermarket_id = 980001$$,
    '42501', NULL,
    'Authenticated users cannot update immutable artifacts'
);

SELECT throws_ok(
    $$DELETE FROM public.intelligence_evaluation_artifacts
       WHERE supermarket_id = 980001$$,
    '42501', NULL,
    'Authenticated users cannot delete immutable artifacts'
);

RESET ROLE;
SET LOCAL ROLE service_role;

SELECT throws_ok(
    $$INSERT INTO public.intelligence_evaluation_artifacts (
        organization_id, supermarket_id, artifact_schema,
        dataset_fingerprint, evaluation_fingerprint, result_fingerprint,
        artifact_fingerprint, selected_model, horizon_days, metrics,
        artifact_payload, provenance_status, identifier_trust
    ) VALUES (
        980002, 980001, 'pri_forecast_evaluation_artifact_v1',
        repeat('a',64), repeat('b',64), repeat('c',64), repeat('d',64),
        'naive_last', 7, '{}'::jsonb,
        jsonb_build_object(
            'schema','pri_forecast_evaluation_artifact_v1',
            'dataset_fingerprint',repeat('a',64),
            'evaluation_fingerprint',repeat('b',64),
            'result_fingerprint',repeat('c',64),
            'artifact_fingerprint',jsonb_build_object('value',repeat('d',64)),
            'provenance_status','partial',
            'identifier_trust','caller_supplied_not_independently_verified'
        ),
        'partial', 'caller_supplied_not_independently_verified'
    )$$,
    '23503', NULL,
    'Composite branch foreign key rejects cross-organization ownership'
);

SELECT * FROM finish();
ROLLBACK;
