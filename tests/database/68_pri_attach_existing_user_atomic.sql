BEGIN;

SELECT plan(8);

INSERT INTO auth.users (id,email)
VALUES
 ('98700000-0000-0000-0000-000000000001','attach.owner@example.test'),
 ('98700000-0000-0000-0000-000000000002','attach.existing@example.test'),
 ('98700000-0000-0000-0000-000000000003','attach.admin@example.test');

INSERT INTO public.organizations (id,name,slug,is_active,subscription_plan)
VALUES (987001,'Existing User Attach Tenant','existing-user-attach-tenant',true,'free');

INSERT INTO public.profiles (id,full_name,role,is_active)
VALUES
 ('98700000-0000-0000-0000-000000000001','Tenant Owner','employee',true),
 ('98700000-0000-0000-0000-000000000002','Existing Employee','employee',true),
 ('98700000-0000-0000-0000-000000000003','Platform Admin','super_admin',true);

INSERT INTO public."Supermarkets" (id,organization_id,name,slug,is_active)
VALUES (987001,987001,'Existing User Branch','existing-user-branch',true);

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 987001,'98700000-0000-0000-0000-000000000001'::uuid,'owner',r.id,true
FROM public.roles r WHERE r.organization_id=987001 AND r.slug='owner';

SELECT ok(
  NOT (
    SELECT p.prosecdef FROM pg_proc p
    JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='public'
      AND p.oid='public.pri_attach_existing_user_atomic(uuid,bigint,uuid,bigint,bigint[])'::regprocedure
  ),
  'public existing-user adapter is SECURITY INVOKER'
);

SELECT ok(
  (
    SELECT p.prosecdef FROM pg_proc p
    JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='private'
      AND p.oid='private.pri_attach_existing_user_atomic(uuid,bigint,uuid,bigint,bigint[])'::regprocedure
  ),
  'privileged existing-user attach is isolated in private schema'
);

SET LOCAL ROLE service_role;
SELECT set_config('request.jwt.claim.sub','98700000-0000-0000-0000-000000000001',true);

SELECT lives_ok(
  $$SELECT public.pri_attach_existing_user_atomic(
      '98700000-0000-0000-0000-000000000001'::uuid,
      987001,
      '98700000-0000-0000-0000-000000000002'::uuid,
      (SELECT id FROM public.roles WHERE organization_id=987001 AND slug='employee'),
      ARRAY[987001]::bigint[]
  )$$,
  'Owner can attach an existing active account'
);

SELECT is(
  (SELECT count(*) FROM public.organization_members WHERE organization_id=987001 AND user_id='98700000-0000-0000-0000-000000000002'::uuid),
  1::bigint,
  'existing account receives one organization membership'
);

SELECT is(
  (SELECT count(*) FROM public.user_supermarket_access WHERE user_id='98700000-0000-0000-0000-000000000002'::uuid AND supermarket_id=987001 AND is_active),
  1::bigint,
  'existing account receives only the selected branch assignment'
);

SELECT is(
  (SELECT role FROM public.profiles WHERE id='98700000-0000-0000-0000-000000000002'::uuid),
  'employee',
  'global profile role remains unchanged'
);

SELECT throws_ok(
  $$SELECT public.pri_attach_existing_user_atomic(
      '98700000-0000-0000-0000-000000000001'::uuid,
      987001,
      '98700000-0000-0000-0000-000000000003'::uuid,
      (SELECT id FROM public.roles WHERE organization_id=987001 AND slug='employee'),
      ARRAY[987001]::bigint[]
  )$$,
  '42501',
  'Las cuentas Super Admin no se pueden convertir en miembros de una organización desde este flujo.',
  'platform Super Admin accounts cannot be attached as tenant users'
);

SELECT throws_ok(
  $$SELECT public.pri_attach_existing_user_atomic(
      '98700000-0000-0000-0000-000000000001'::uuid,
      987001,
      '98700000-0000-0000-0000-000000000002'::uuid,
      (SELECT id FROM public.roles WHERE organization_id=987001 AND slug='employee'),
      ARRAY[987001]::bigint[]
  )$$,
  'P0001',
  'El usuario ya tiene una membresía en esta organización.',
  'duplicate membership attachment is rejected'
);

SELECT * FROM finish();
ROLLBACK;
