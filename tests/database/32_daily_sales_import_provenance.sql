BEGIN;

SELECT plan(29);

INSERT INTO auth.users (id, email)
VALUES
    ('97000000-0000-0000-0000-000000000001', 'provenance.owner.a@example.test'),
    ('97000000-0000-0000-0000-000000000002', 'provenance.owner.b@example.test'),
    ('97000000-0000-0000-0000-000000000003', 'provenance.employee.a@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (970001, 'Provenance Tenant A', 'provenance-tenant-a', true, 'free'),
    (970002, 'Provenance Tenant B', 'provenance-tenant-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('97000000-0000-0000-0000-000000000001', 'Provenance Owner A', 'owner', true),
    ('97000000-0000-0000-0000-000000000002', 'Provenance Owner B', 'owner', true),
    ('97000000-0000-0000-0000-000000000003', 'Provenance Employee A', 'employee', true)
ON CONFLICT (id) DO UPDATE
SET full_name = EXCLUDED.full_name,
    role = EXCLUDED.role,
    is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 970001, '97000000-0000-0000-0000-000000000001'::uuid, r.id, true
  FROM public.roles r
 WHERE r.organization_id = 970001 AND r.slug = 'owner';

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 970002, '97000000-0000-0000-0000-000000000002'::uuid, r.id, true
  FROM public.roles r
 WHERE r.organization_id = 970002 AND r.slug = 'owner';

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 970001, '97000000-0000-0000-0000-000000000003'::uuid, r.id, true
  FROM public.roles r
 WHERE r.organization_id = 970001 AND r.slug = 'employee';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (970001, 970001, 'Provenance Branch A', 'provenance-branch-a', true),
    (970002, 970002, 'Provenance Branch B', 'provenance-branch-b', true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES
    (970101, 970001, 'PROV-A-001', 'Provenance Product A', true),
    (970201, 970002, 'PROV-B-001', 'Provenance Product B', true);

INSERT INTO public.user_supermarket_access (user_id, supermarket_id, is_active)
VALUES ('97000000-0000-0000-0000-000000000003', 970001, true);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '97000000-0000-0000-0000-000000000001',
    true
);

INSERT INTO public.csv_imports (
    id, supermarket_id, uploaded_by, file_name, import_type, status,
    rows_processed, rows_failed, coverage_start, coverage_end
)
VALUES (
    970001, 970001, auth.uid(), 'daily-sales.csv', 'daily_sales', 'processing',
    0, 0, DATE '2026-12-01', DATE '2026-12-02'
);

SELECT ok(
    has_function_privilege(
        'authenticated',
        'public.pri_import_daily_sales_observation(bigint,bigint,bigint,date,numeric,numeric,integer)',
        'EXECUTE'
    ),
    'Authenticated can execute the guarded daily-sales import RPC'
);

SELECT ok(
    NOT has_function_privilege(
        'anon',
        'public.pri_import_daily_sales_observation(bigint,bigint,bigint,date,numeric,numeric,integer)',
        'EXECUTE'
    ),
    'Anonymous role cannot execute the daily-sales import RPC'
);

SELECT ok(
    NOT has_table_privilege('authenticated', 'public.daily_sales_import_observations', 'INSERT')
    AND NOT has_table_privilege('authenticated', 'public.daily_sales_import_observations', 'UPDATE')
    AND NOT has_table_privilege('authenticated', 'public.daily_sales_import_observations', 'DELETE'),
    'Authenticated has no direct write privileges on immutable provenance rows'
);

SELECT ok(
    NOT (SELECT p.prosecdef
           FROM pg_proc p
          WHERE p.oid = 'public.pri_import_daily_sales_observation(bigint,bigint,bigint,date,numeric,numeric,integer)'::regprocedure),
    'Public daily-sales import RPC is a SECURITY INVOKER wrapper'
);

SELECT ok(
    (SELECT array_position(p.proconfig, 'search_path=""') IS NOT NULL
       FROM pg_proc p
      WHERE p.oid = 'public.pri_import_daily_sales_observation(bigint,bigint,bigint,date,numeric,numeric,integer)'::regprocedure),
    'Daily-sales import RPC fixes an empty search_path'
);

SELECT ok(
    (SELECT pg_get_userbyid(p.proowner) = 'postgres'
       FROM pg_proc p
      WHERE p.oid = 'public.pri_import_daily_sales_observation(bigint,bigint,bigint,date,numeric,numeric,integer)'::regprocedure),
    'Daily-sales import RPC is owned by the controlled postgres migration role'
);

SELECT ok(
    NOT EXISTS (
        SELECT 1
          FROM pg_proc p,
               LATERAL aclexplode(COALESCE(p.proacl, acldefault('f', p.proowner))) acl
         WHERE p.oid = 'public.pri_import_daily_sales_observation(bigint,bigint,bigint,date,numeric,numeric,integer)'::regprocedure
           AND acl.grantee = 0
           AND acl.privilege_type = 'EXECUTE'
    ),
    'PUBLIC has no direct EXECUTE grant on the daily-sales import RPC'
);

SELECT ok(
    (SELECT p.prosecdef
            AND array_position(p.proconfig, 'search_path=""') IS NOT NULL
            AND pg_get_userbyid(p.proowner) = 'postgres'
            AND has_function_privilege('authenticated', p.oid, 'EXECUTE')
            AND NOT has_function_privilege('anon', p.oid, 'EXECUTE')
       FROM pg_proc p
      WHERE p.oid = 'private.pri_import_daily_sales_observation(bigint,bigint,bigint,date,numeric,numeric,integer)'::regprocedure),
    'Private implementation is SECURITY DEFINER, locked to an empty search_path and executable only by authenticated service roles'
);

SELECT lives_ok(
    $$SELECT public.pri_import_daily_sales_observation(
        970001, 970001, 970101, DATE '2026-12-01', 0, 0, 2
    )$$,
    'Authorized owner can import a zero-sales observation with provenance'
);

SELECT is(
    (SELECT count(*) FROM public.daily_sales
      WHERE supermarket_id = 970001 AND product_id = 970101
        AND sale_date = DATE '2026-12-01' AND quantity_sold = 0),
    1::bigint,
    'Explicit zero sales is stored as an observed daily-sales fact'
);

SELECT is(
    (SELECT count(*) FROM public.daily_sales_import_observations
      WHERE import_id = 970001 AND supermarket_id = 970001
        AND product_id = 970101 AND sale_date = DATE '2026-12-01'
        AND quantity_sold = 0 AND source_row_number = 2
        AND created_by = auth.uid()),
    1::bigint,
    'Immutable provenance snapshot records import, tenant, product, zero and source row'
);

SELECT is(
    (SELECT status FROM public.csv_import_rows
      WHERE import_id = 970001 AND supermarket_id = 970001
        AND source_row_number = 2),
    'committed',
    'The source row is marked committed in the row ledger'
);

SELECT is(
    (SELECT target_table FROM public.csv_import_rows
      WHERE import_id = 970001 AND source_row_number = 2),
    'daily_sales',
    'The row ledger identifies the daily sales destination'
);

SELECT is(
    (SELECT target_record_id FROM public.csv_import_rows
      WHERE import_id = 970001 AND source_row_number = 2),
    (SELECT id FROM public.daily_sales
      WHERE supermarket_id = 970001 AND product_id = 970101
        AND sale_date = DATE '2026-12-01'),
    'The row ledger points to the exact committed daily sales record'
);

SELECT is(
    (SELECT created_by FROM public.csv_import_rows
      WHERE import_id = 970001 AND source_row_number = 2),
    auth.uid(),
    'The row ledger records the authenticated actor'
);

SELECT throws_ok(
    $$SELECT public.pri_import_daily_sales_observation(
        970001, 970001, 970101, DATE '2026-12-01', 1, 1, 3
    )$$,
    '23505',
    NULL,
    'Duplicate branch/product/day observation is rejected, not silently overwritten'
);

SELECT is(
    (SELECT count(*) FROM public.csv_import_rows
      WHERE import_id = 970001 AND source_row_number = 3),
    0::bigint,
    'A rejected duplicate observation leaves no committed row-ledger entry'
);

SELECT throws_ok(
    $$SELECT public.pri_import_daily_sales_observation(
        970001, 970001, 970201, DATE '2026-12-01', 1, 1, 3
    )$$,
    '23503',
    NULL,
    'Cross-branch product reference is rejected'
);

SELECT throws_ok(
    $$SELECT public.pri_import_daily_sales_observation(
        970001, 970001, 970101, DATE '2026-12-03', 1, 1, 3
    )$$,
    '42501',
    NULL,
    'Observation outside the uploader-declared period is rejected'
);

SELECT throws_ok(
    $$SELECT public.pri_import_daily_sales_observation(
        970001, 970001, 970101, DATE '2026-12-01', 'NaN'::numeric, 0, 4
    )$$,
    '22023',
    NULL,
    'Non-finite sales quantities are rejected'
);

SELECT throws_ok(
    $$SELECT public.pri_import_daily_sales_observation(
        970001, 970001, 970101, DATE '2026-12-01', 1, 1, 10002
    )$$,
    '22023',
    NULL,
    'Source row numbers beyond the bounded CSV contract are rejected'
);

SELECT throws_ok(
    $$UPDATE public.daily_sales_import_observations
         SET quantity_sold = 9
       WHERE import_id = 970001$$,
    '42501',
    NULL,
    'Authenticated cannot mutate immutable provenance rows'
);

SELECT throws_ok(
    $$DELETE FROM public.daily_sales_import_observations
       WHERE import_id = 970001$$,
    '42501',
    NULL,
    'Authenticated cannot delete immutable provenance rows'
);

SELECT throws_ok(
    $$UPDATE public.csv_imports
         SET coverage_start = DATE '2026-11-30'
       WHERE id = 970001 AND supermarket_id = 970001$$,
    '42501',
    NULL,
    'Uploader-declared coverage start cannot be rewritten after import creation'
);

SELECT throws_ok(
    $$UPDATE public.csv_imports
         SET coverage_end = DATE '2026-12-03'
       WHERE id = 970001 AND supermarket_id = 970001$$,
    '42501',
    NULL,
    'Uploader-declared coverage end cannot be rewritten after import creation'
);

UPDATE public.csv_imports
   SET status = 'completed'
 WHERE id = 970001 AND supermarket_id = 970001;

SELECT throws_ok(
    $$SELECT public.pri_import_daily_sales_observation(
        970001, 970001, 970101, DATE '2026-12-02', 1, 1, 4
    )$$,
    '42501',
    NULL,
    'Completed import cannot accept additional provenance rows'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '97000000-0000-0000-0000-000000000002',
    true
);

SELECT is(
    (SELECT count(*) FROM public.daily_sales_import_observations
      WHERE import_id = 970001),
    0::bigint,
    'Another tenant cannot read the first tenant import observations'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '97000000-0000-0000-0000-000000000003',
    true
);

SELECT throws_ok(
    $$SELECT public.pri_import_daily_sales_observation(
        970001, 970001, 970101, DATE '2026-12-02', 1, 1, 4
    )$$,
    '42501',
    NULL,
    'Employee without imports.create and sales.create cannot execute the guarded import'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '97000000-0000-0000-0000-000000000002',
    true
);

SELECT throws_ok(
    $$SELECT public.pri_import_daily_sales_observation(
        970001, 970001, 970101, DATE '2026-12-02', 1, 1, 4
    )$$,
    '42501',
    NULL,
    'Another tenant cannot append rows to the first tenant import'
);

SELECT * FROM finish();

ROLLBACK;
