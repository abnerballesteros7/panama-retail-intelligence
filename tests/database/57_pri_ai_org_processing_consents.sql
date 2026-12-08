BEGIN;

SELECT plan(8);

INSERT INTO auth.users (id, email)
VALUES
    ('98710000-0000-0000-0000-000000000001', 'pri-consent-owner@example.test'),
    ('98710000-0000-0000-0000-000000000002', 'pri-consent-superadmin@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES (987100, 'PRI Consent Test Organization', 'pri-consent-test-org', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('98710000-0000-0000-0000-000000000001', 'PRI Consent Owner', 'owner', true),
    ('98710000-0000-0000-0000-000000000002', 'PRI Consent Super Admin', 'super_admin', true);

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 987100, '98710000-0000-0000-0000-000000000001'::uuid, r.id, true
FROM public.roles r
WHERE r.organization_id = 987100
  AND r.slug = 'owner';

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '98710000-0000-0000-0000-000000000001',
    true
);

SELECT lives_ok(
    $$INSERT INTO public.pri_ai_org_processing_consents
        (organization_id, provider, notice_version, approved_by)
      VALUES
        (987100, 'cloudflare_workers_ai', 'test-notice-v1',
         '98710000-0000-0000-0000-000000000001')$$,
    'Owner can explicitly approve processing for their organization'
);

SELECT is(
    (SELECT count(*) FROM public.pri_ai_org_processing_consents
      WHERE organization_id = 987100),
    1::bigint,
    'Owner consent is stored for exactly the selected organization'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '98710000-0000-0000-0000-000000000002',
    true
);

SELECT is(
    private.can_manage_org(987100),
    true,
    'Fixture confirms Super Admin has platform-level organization management'
);

SELECT throws_ok(
    $$INSERT INTO public.pri_ai_org_processing_consents
        (organization_id, provider, notice_version, approved_by)
      VALUES
        (987100, 'cloudflare_workers_ai', 'test-notice-v1',
         '98710000-0000-0000-0000-000000000002')$$,
    '42501',
    NULL,
    'Super Admin cannot substitute for the organization Owner consent'
);

SELECT is(
    (WITH changed AS (
        UPDATE public.pri_ai_org_processing_consents
           SET revoked_at = now(),
               revoked_by = '98710000-0000-0000-0000-000000000002'
         WHERE organization_id = 987100
        RETURNING organization_id
    )
    SELECT count(*) FROM changed),
    0::bigint,
    'Super Admin cannot revoke consent without Owner membership'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '98710000-0000-0000-0000-000000000001',
    true
);

SELECT lives_ok(
    $$UPDATE public.pri_ai_org_processing_consents
         SET revoked_at = now(),
             revoked_by = auth.uid(),
             updated_at = now()
       WHERE organization_id = 987100$$,
    'Owner can revoke their organization consent'
);

SELECT is(
    (SELECT revoked_by FROM public.pri_ai_org_processing_consents
      WHERE organization_id = 987100),
    '98710000-0000-0000-0000-000000000001'::uuid,
    'Revocation audit identifies the acting Owner'
);

SELECT ok(
    (SELECT revoked_at IS NOT NULL
       FROM public.pri_ai_org_processing_consents
      WHERE organization_id = 987100),
    'Revocation timestamp is persisted'
);

SELECT * FROM finish();
ROLLBACK;
