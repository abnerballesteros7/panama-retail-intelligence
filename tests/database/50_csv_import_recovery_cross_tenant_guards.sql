BEGIN;
SELECT plan(4);

-- Two independent tenants with valid Owner memberships.
INSERT INTO auth.users(id,email)
VALUES
    ('99800000-0000-0000-0000-000000000003','recovery-tenant-a@example.test'),
    ('99800000-0000-0000-0000-000000000004','recovery-tenant-b@example.test');

INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES
    (998003,'Recovery Tenant A','recovery-tenant-a',true,'free'),
    (998004,'Recovery Tenant B','recovery-tenant-b',true,'free');

INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES
    ('99800000-0000-0000-0000-000000000003','Recovery Owner A','owner',true),
    ('99800000-0000-0000-0000-000000000004','Recovery Owner B','owner',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT o.id, u.user_id, r.id, true
FROM (VALUES
    (998003,'99800000-0000-0000-0000-000000000003'::uuid),
    (998004,'99800000-0000-0000-0000-000000000004'::uuid)
) AS u(organization_id,user_id)
JOIN public.organizations o ON o.id=u.organization_id
JOIN public.roles r ON r.organization_id=o.id AND r.slug='owner';

INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES
    (998003,998003,'Recovery Tenant A Branch','recovery-tenant-a-branch',true),
    (998004,998004,'Recovery Tenant B Branch','recovery-tenant-b-branch',true);

-- Owner B is authenticated and has import permissions in tenant B only.
SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '99800000-0000-0000-0000-000000000004',
    true
);

SELECT is(
    private.can_access_supermarket(998004),
    true,
    'Tenant B Owner retains access to their own branch'
);

SELECT throws_ok(
    $$SELECT public.pri_claim_csv_import_recovery(998003::bigint,998003::bigint,'cross-tenant.csv','{"original_import_id":998003,"branch_id":998003,"import_type":"products","expected_rows":[2],"candidates":[],"validation_errors":[]}'::jsonb)$$,
    '42501', NULL,
    'Tenant B cannot claim a recovery in Tenant A'
);

SELECT throws_ok(
    $$SELECT public.pri_match_csv_import_recovery_rows(998003,998003,'[]'::jsonb)$$,
    '42501', NULL,
    'Tenant B cannot match recovery rows in Tenant A'
);

SELECT throws_ok(
    $$SELECT public.pri_finalize_csv_import_recovery(998003,998003,ARRAY[2])$$,
    '42501', NULL,
    'Tenant B cannot finalize a recovery in Tenant A'
);

SELECT * FROM finish();
ROLLBACK;
