BEGIN;

SELECT plan(26);

INSERT INTO auth.users (id, email)
VALUES
    ('98000000-0000-0000-0000-000000000011', 'eval.write.owner@example.test'),
    ('98000000-0000-0000-0000-000000000012', 'eval.write.manager@example.test'),
    ('98000000-0000-0000-0000-000000000013', 'eval.write.analyst@example.test'),
    ('98000000-0000-0000-0000-000000000014', 'eval.write.employee@example.test'),
    ('98000000-0000-0000-0000-000000000015', 'eval.write.other@example.test'),
    ('98000000-0000-0000-0000-000000000016', 'eval.write.superadmin@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (980011, 'Evaluation Write Tenant A', 'evaluation-write-tenant-a', true, 'free'),
    (980012, 'Evaluation Write Tenant B', 'evaluation-write-tenant-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('98000000-0000-0000-0000-000000000011', 'Evaluation Owner', 'owner', true),
    ('98000000-0000-0000-0000-000000000012', 'Evaluation Manager', 'manager', true),
    ('98000000-0000-0000-0000-000000000013', 'Evaluation Analyst', 'analyst', true),
    ('98000000-0000-0000-0000-000000000014', 'Evaluation Employee', 'employee', true),
    ('98000000-0000-0000-0000-000000000015', 'Other Tenant Owner', 'owner', true),
    ('98000000-0000-0000-0000-000000000016', 'Evaluation Super Admin', 'super_admin', true)
ON CONFLICT (id) DO UPDATE
SET full_name = EXCLUDED.full_name,
    role = EXCLUDED.role,
    is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 980011, u.user_id, r.id, true
FROM (
    VALUES
        ('98000000-0000-0000-0000-000000000011'::uuid, 'owner'),
        ('98000000-0000-0000-0000-000000000012'::uuid, 'manager'),
        ('98000000-0000-0000-0000-000000000013'::uuid, 'analyst'),
        ('98000000-0000-0000-0000-000000000014'::uuid, 'employee')
) AS u(user_id, role_slug)
JOIN public.roles r
  ON r.organization_id = 980011
 AND r.slug = u.role_slug;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 980012, '98000000-0000-0000-0000-000000000015'::uuid, r.id, true
FROM public.roles r
WHERE r.organization_id = 980012
  AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (980011, 980011, 'Evaluation Write Branch A', 'evaluation-write-branch-a', true),
    (980012, 980012, 'Evaluation Write Branch B', 'evaluation-write-branch-b', true);

INSERT INTO public.user_supermarket_access (user_id, supermarket_id, is_active)
VALUES
    ('98000000-0000-0000-0000-000000000012', 980011, true),
    ('98000000-0000-0000-0000-000000000013', 980011, true),
    ('98000000-0000-0000-0000-000000000014', 980011, true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES
    (980011, 980011, 'EVAL-WRITE-A', 'Evaluation Product A', true),
    (980012, 980012, 'EVAL-WRITE-B', 'Evaluation Product B', true);

CREATE TEMP TABLE evaluation_rpc_fixtures (
    fixture_name text PRIMARY KEY,
    artifact jsonb NOT NULL,
    metrics jsonb NOT NULL
) ON COMMIT DROP;

INSERT INTO evaluation_rpc_fixtures (fixture_name, artifact, metrics)
SELECT
    item.fixture_name,
    jsonb_build_object(
        'schema', 'pri_forecast_evaluation_artifact_v1',
        'dataset_fingerprint', item.dataset_fp,
        'evaluation_fingerprint', item.evaluation_fp,
        'result_fingerprint', item.result_fp,
        'execution_provenance', jsonb_build_object(
            'source_revision', 'unknown',
            'dependency_lock_sha256', 'unknown',
            'runtime_python', 'unknown',
            'container_image_digest', 'unknown'
        ),
        'provenance_status', 'partial',
        'missing_provenance_fields', jsonb_build_array(
            'source_revision',
            'dependency_lock_sha256',
            'runtime_python',
            'container_image_digest'
        ),
        'identifier_trust', 'caller_supplied_not_independently_verified',
        'artifact_fingerprint', jsonb_build_object(
            'algorithm', 'sha256',
            'canonicalization', 'pri_forecast_evaluation_artifact_v1',
            'value', item.artifact_fp
        )
    ),
    jsonb_build_object(
        'mae', 1.25,
        'wape', 0.08,
        'bias_units_per_day', -0.2,
        'bias_pct', -0.01,
        'observations', 7
    )
FROM (
    VALUES
        ('owner', repeat('1',64), repeat('2',64), repeat('3',64), repeat('4',64)),
        ('manager', repeat('5',64), repeat('6',64), repeat('7',64), repeat('8',64)),
        ('analyst', repeat('9',64), repeat('a',64), repeat('b',64), repeat('c',64)),
        ('employee', repeat('d',64), repeat('e',64), repeat('f',64), repeat('0',64)),
        ('invalid', repeat('1',64), repeat('2',64), repeat('3',64), 'not-a-fingerprint')
) AS item(fixture_name, dataset_fp, evaluation_fp, result_fp, artifact_fp);

INSERT INTO evaluation_rpc_fixtures (fixture_name, artifact, metrics)
SELECT
    'conflict',
    artifact,
    jsonb_build_object(
        'mae', 99,
        'wape', 0.08,
        'bias_units_per_day', -0.2,
        'bias_pct', -0.01,
        'observations', 7
    )
FROM evaluation_rpc_fixtures
WHERE fixture_name = 'owner';

GRANT SELECT ON evaluation_rpc_fixtures TO authenticated;

SELECT ok(
    EXISTS (
        SELECT 1 FROM public.permissions
        WHERE permission_key = 'intelligence.evaluations.write'
    ),
    'The evaluation-write permission exists'
);

SELECT ok(
    EXISTS (
        SELECT 1
        FROM public.role_permissions rp
        JOIN public.roles r ON r.id = rp.role_id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE r.organization_id = 980011
          AND r.slug = 'owner'
          AND p.permission_key = 'intelligence.evaluations.write'
    ),
    'Owner receives evaluation-write permission'
);

SELECT ok(
    EXISTS (
        SELECT 1
        FROM public.role_permissions rp
        JOIN public.roles r ON r.id = rp.role_id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE r.organization_id = 980011
          AND r.slug = 'manager'
          AND p.permission_key = 'intelligence.evaluations.write'
    ),
    'Manager receives evaluation-write permission'
);

SELECT ok(
    EXISTS (
        SELECT 1
        FROM public.role_permissions rp
        JOIN public.roles r ON r.id = rp.role_id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE r.organization_id = 980011
          AND r.slug = 'analyst'
          AND p.permission_key = 'intelligence.evaluations.write'
    ),
    'Analyst receives evaluation-write permission'
);

SELECT ok(
    NOT EXISTS (
        SELECT 1
        FROM public.role_permissions rp
        JOIN public.roles r ON r.id = rp.role_id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE r.organization_id = 980011
          AND r.slug = 'employee'
          AND p.permission_key = 'intelligence.evaluations.write'
    ),
    'Employee does not receive evaluation-write permission'
);

SELECT ok(
    NOT has_table_privilege(
        'authenticated', 'public.intelligence_evaluation_artifacts', 'INSERT'
    ),
    'Authenticated users still cannot insert directly into the artifact table'
);

SELECT ok(
    NOT has_function_privilege(
        'anon',
        'public.persist_intelligence_evaluation_artifact(bigint,bigint,jsonb,text,integer,jsonb)',
        'EXECUTE'
    )
    AND has_function_privilege(
        'authenticated',
        'public.persist_intelligence_evaluation_artifact(bigint,bigint,jsonb,text,integer,jsonb)',
        'EXECUTE'
    ),
    'Only authenticated users can execute the public persistence RPC'
);

SELECT ok(
    NOT has_function_privilege(
        'anon',
        'private.persist_intelligence_evaluation_artifact(bigint,bigint,jsonb,text,integer,jsonb)',
        'EXECUTE'
    )
    AND has_function_privilege(
        'authenticated',
        'private.persist_intelligence_evaluation_artifact(bigint,bigint,jsonb,text,integer,jsonb)',
        'EXECUTE'
    ),
    'The private implementation is not executable by anon'
);

SELECT ok(
    NOT (SELECT prosecdef FROM pg_proc
         WHERE oid = 'public.persist_intelligence_evaluation_artifact(bigint,bigint,jsonb,text,integer,jsonb)'::regprocedure)
    AND (SELECT prosecdef FROM pg_proc
         WHERE oid = 'private.persist_intelligence_evaluation_artifact(bigint,bigint,jsonb,text,integer,jsonb)'::regprocedure),
    'The public wrapper is SECURITY INVOKER and the private writer is SECURITY DEFINER'
);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000011', true);

SELECT ok(
    public.persist_intelligence_evaluation_artifact(
        980011, 980011,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'owner'),
        'seasonal_naive_7', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'owner')
    ) > 0,
    'Owner can persist an artifact for an authorized branch'
);

SELECT ok(
    public.persist_intelligence_evaluation_artifact(
        980011, 980011,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'owner'),
        'seasonal_naive_7', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'owner')
    ) > 0,
    'Retrying the same artifact is idempotent'
);

SELECT is(
    (SELECT count(*) FROM public.intelligence_evaluation_artifacts
     WHERE supermarket_id = 980011),
    1::bigint,
    'Idempotent retry does not create a duplicate row'
);

SELECT throws_ok(
    $$SELECT public.persist_intelligence_evaluation_artifact(
        980011, 980011,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'conflict'),
        'seasonal_naive_7', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'conflict')
    )$$,
    '23505', NULL,
    'A reused fingerprint with different content is rejected'
);

SELECT is(
    (SELECT created_by FROM public.intelligence_evaluation_artifacts
     WHERE supermarket_id = 980011),
    '98000000-0000-0000-0000-000000000011'::uuid,
    'The database derives created_by from auth.uid()'
);

SELECT is(
    (SELECT organization_id FROM public.intelligence_evaluation_artifacts
     WHERE supermarket_id = 980011),
    980011::bigint,
    'The database derives organization_id from the branch'
);

SELECT is(
    (SELECT product_id FROM public.intelligence_evaluation_artifacts
     WHERE supermarket_id = 980011
       AND artifact_fingerprint = repeat('4', 64)),
    980011::bigint,
    'The artifact keeps an explicit product reference within its branch'
);

SELECT throws_ok(
    $$SELECT public.persist_intelligence_evaluation_artifact(
        980011, 980011,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'invalid'),
        'seasonal_naive_7', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'invalid')
    )$$,
    '22023', NULL,
    'Malformed fingerprints are rejected'
);

SELECT throws_ok(
    $$SELECT public.persist_intelligence_evaluation_artifact(
        980011, 980012,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'manager'),
        'moving_average_7', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'manager')
    )$$,
    '23503', NULL,
    'A product from another branch is rejected'
);

SELECT set_config('request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000012', true);

SELECT ok(
    public.persist_intelligence_evaluation_artifact(
        980011, 980011,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'manager'),
        'moving_average_7', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'manager')
    ) > 0,
    'Manager can persist an artifact for an assigned branch'
);

SELECT set_config('request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000013', true);

SELECT ok(
    public.persist_intelligence_evaluation_artifact(
        980011, 980011,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'analyst'),
        'naive_last', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'analyst')
    ) > 0,
    'Analyst can persist an artifact for an assigned branch'
);

SELECT set_config('request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000014', true);

SELECT throws_ok(
    $$SELECT public.persist_intelligence_evaluation_artifact(
        980011, 980011,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'employee'),
        'linear_trend_28', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'employee')
    )$$,
    '42501', NULL,
    'Employee cannot persist evaluation artifacts'
);

SELECT set_config('request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000011', true);

SELECT is(
    (SELECT count(*) FROM public.intelligence_evaluation_artifacts
     WHERE supermarket_id = 980011),
    3::bigint,
    'Only Owner, Manager and Analyst artifacts were stored'
);

SELECT set_config('request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000011', true);

SELECT throws_ok(
    $$SELECT public.persist_intelligence_evaluation_artifact(
        980012, 980012,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'manager'),
        'moving_average_7', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'manager')
    )$$,
    '42501', NULL,
    'A tenant cannot persist artifacts for another tenant branch'
);

SELECT set_config('request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000016', true);

SELECT throws_ok(
    $$SELECT public.persist_intelligence_evaluation_artifact(
        980011, 980011,
        (SELECT artifact FROM evaluation_rpc_fixtures WHERE fixture_name = 'manager'),
        'moving_average_7', 7,
        (SELECT metrics FROM evaluation_rpc_fixtures WHERE fixture_name = 'manager')
    )$$,
    '42501', NULL,
    'Super Admin cannot use the customer evaluation writer'
);

SELECT set_config('request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000014', true);

SELECT is(
    (SELECT count(*) FROM public.intelligence_evaluation_artifacts),
    0::bigint,
    'Employee cannot read evaluation artifacts without the read permission'
);

RESET ROLE;
SET LOCAL ROLE service_role;

SELECT throws_ok(
    $$UPDATE public.intelligence_evaluation_artifacts
       SET selected_model = 'tampered'
     WHERE supermarket_id = 980011$$,
    '42501', NULL,
    'The append-only trigger blocks service-role updates too'
);

SELECT * FROM finish();
ROLLBACK;
