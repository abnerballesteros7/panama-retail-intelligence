BEGIN;

SELECT plan(6);

INSERT INTO auth.users (id,email)
VALUES
 ('98600000-0000-0000-0000-000000000001','membership.owner@example.test'),
 ('98600000-0000-0000-0000-000000000002','membership.employee@example.test'),
 ('98600000-0000-0000-0000-000000000003','membership.superadmin@example.test');

INSERT INTO public.organizations (id,name,slug,is_active,subscription_plan)
VALUES (986001,'Membership Removal Tenant','membership-removal-tenant',true,'free');

INSERT INTO public.profiles (id,full_name,role,is_active)
VALUES
 ('98600000-0000-0000-0000-000000000001','Tenant Owner','employee',true),
 ('98600000-0000-0000-0000-000000000002','Tenant Employee','employee',true),
 ('98600000-0000-0000-0000-000000000003','Platform Admin','super_admin',true);

INSERT INTO public."Supermarkets" (id,organization_id,name,slug,is_active)
VALUES (986001,986001,'Membership Branch','membership-branch',true);

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 986001,'98600000-0000-0000-0000-000000000001'::uuid,'owner',r.id,true
FROM public.roles r WHERE r.organization_id=986001 AND r.slug='owner';

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 986001,'98600000-0000-0000-0000-000000000002'::uuid,'employee',r.id,true
FROM public.roles r WHERE r.organization_id=986001 AND r.slug='employee';

INSERT INTO public.user_supermarket_access(user_id,supermarket_id,is_active)
VALUES ('98600000-0000-0000-0000-000000000002',986001,true);

SELECT ok(
  NOT (
    SELECT p.prosecdef FROM pg_proc p
    JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='public'
      AND p.oid='public.pri_remove_org_member_atomic(uuid,bigint,bigint)'::regprocedure
  ),
  'public membership removal adapter is SECURITY INVOKER'
);

SELECT ok(
  (
    SELECT p.prosecdef FROM pg_proc p
    JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='private'
      AND p.oid='private.pri_remove_org_member_atomic(uuid,bigint,bigint)'::regprocedure
  ),
  'privileged membership removal is isolated in private schema'
);

SET LOCAL ROLE service_role;
SELECT set_config('request.jwt.claim.sub','98600000-0000-0000-0000-000000000001',true);

SELECT lives_ok(
  $$SELECT public.pri_remove_org_member_atomic(
      '98600000-0000-0000-0000-000000000001'::uuid,
      986001,
      (SELECT id FROM public.organization_members WHERE organization_id=986001 AND user_id='98600000-0000-0000-0000-000000000002'::uuid)
  )$$,
  'Owner can remove an employee membership'
);

SELECT is(
  (SELECT count(*) FROM public.organization_members WHERE organization_id=986001 AND user_id='98600000-0000-0000-0000-000000000002'::uuid),
  0::bigint,
  'employee membership is removed'
);

SELECT is(
  (SELECT count(*) FROM public.profiles WHERE id='98600000-0000-0000-0000-000000000002'::uuid),
  1::bigint,
  'global profile and Auth account are preserved'
);

SELECT set_config('request.jwt.claim.sub','98600000-0000-0000-0000-000000000003',true);
SELECT throws_ok(
  $$SELECT public.pri_remove_org_member_atomic(
      '98600000-0000-0000-0000-000000000003'::uuid,
      986001,
      (SELECT id FROM public.organization_members WHERE organization_id=986001 AND user_id='98600000-0000-0000-0000-000000000001'::uuid)
  )$$,
  'P0001',
  'No puedes retirar al último Owner activo de la organización.',
  'Super Admin cannot remove the last active Owner'
);

SELECT * FROM finish();
ROLLBACK;
