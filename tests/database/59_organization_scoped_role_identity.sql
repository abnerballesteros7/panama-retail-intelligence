BEGIN;

SELECT plan(11);

SELECT ok(
  position('users.manage' in pg_get_functiondef('private.assert_org_user_admin(uuid,bigint)'::regprocedure)) > 0,
  'La administración de usuarios exige el permiso tenant users.manage'
);

SELECT ok(
  position('v_profile_role IS DISTINCT FROM ''owner''' in pg_get_functiondef('private.assert_org_user_admin(uuid,bigint)'::regprocedure)) = 0,
  'La autorización Owner no depende del rol global del perfil'
);

SELECT ok(
  position('UPDATE public.profiles SET role=' in pg_get_functiondef('public.pri_update_org_member_role_atomic(uuid,bigint,bigint,bigint)'::regprocedure)) = 0,
  'Cambiar el rol organizacional no modifica el rol global del perfil'
);

SELECT ok(
  position('El usuario tiene otro rol activo incompatible en otra organización.' in pg_get_functiondef('public.pri_update_org_member_role_atomic(uuid,bigint,bigint,bigint)'::regprocedure)) = 0,
  'Un usuario puede tener roles diferentes en organizaciones distintas'
);

SELECT ok(
  position('role=''employee''' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0
  AND position('role=v_role_slug' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) = 0,
  'La invitación conserva employee como perfil global y asigna rol por membresía'
);


-- Behavioral fixtures: the same employee is assigned different tenant roles.
INSERT INTO auth.users (id)
VALUES
  ('93100000-0000-0000-0000-000000000001'),
  ('93100000-0000-0000-0000-000000000002'),
  ('93100000-0000-0000-0000-000000000003');

INSERT INTO public.organizations (id,name,slug,is_active,subscription_plan)
VALUES
  (931001,'PRI Role Identity A','pri-role-identity-a',true,'free'),
  (931002,'PRI Role Identity B','pri-role-identity-b',true,'free');

INSERT INTO public."Supermarkets" (id,organization_id,name,slug,is_active)
VALUES
  (931001,931001,'PRI Role Identity Branch A','pri-role-identity-branch-a',true),
  (931002,931002,'PRI Role Identity Branch B','pri-role-identity-branch-b',true);

INSERT INTO public.profiles (id,full_name,role,is_active)
VALUES
  ('93100000-0000-0000-0000-000000000001','PRI Tenant Owner','employee',true),
  ('93100000-0000-0000-0000-000000000002','PRI Multi Tenant Employee','employee',true),
  ('93100000-0000-0000-0000-000000000003','PRI Tenant Manager','employee',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 931001,'93100000-0000-0000-0000-000000000001','owner',r.id,true
FROM public.roles r WHERE r.organization_id=931001 AND r.slug='owner';

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 931002,'93100000-0000-0000-0000-000000000001','owner',r.id,true
FROM public.roles r WHERE r.organization_id=931002 AND r.slug='owner';

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 931001,'93100000-0000-0000-0000-000000000003','manager',r.id,true
FROM public.roles r WHERE r.organization_id=931001 AND r.slug='manager';

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT org_id,'93100000-0000-0000-0000-000000000002','employee',r.id,true
FROM (VALUES (931001::bigint),(931002::bigint)) orgs(org_id)
JOIN public.roles r ON r.organization_id=orgs.org_id AND r.slug='employee';

SELECT lives_ok(
  $$SELECT public.pri_update_org_member_role_atomic(
    '93100000-0000-0000-0000-000000000001'::uuid,
    931001,
    (SELECT id FROM public.organization_members WHERE organization_id=931001 AND user_id='93100000-0000-0000-0000-000000000002'),
    (SELECT id FROM public.roles WHERE organization_id=931001 AND slug='manager')
  )$$,
  'Owner can change a tenant member role with a global employee profile'
);

SELECT is(
  (SELECT role FROM public.organization_members WHERE organization_id=931001 AND user_id='93100000-0000-0000-0000-000000000002'),
  'manager',
  'First organization stores Manager membership role'
);

SELECT is(
  (SELECT role FROM public.profiles WHERE id='93100000-0000-0000-0000-000000000002'),
  'employee',
  'Changing tenant role does not change global profile role'
);

SELECT lives_ok(
  $$SELECT public.pri_update_org_member_role_atomic(
    '93100000-0000-0000-0000-000000000001'::uuid,
    931002,
    (SELECT id FROM public.organization_members WHERE organization_id=931002 AND user_id='93100000-0000-0000-0000-000000000002'),
    (SELECT id FROM public.roles WHERE organization_id=931002 AND slug='analyst')
  )$$,
  'The same user can receive a different role in another organization'
);

SELECT is(
  (SELECT role FROM public.organization_members WHERE organization_id=931002 AND user_id='93100000-0000-0000-0000-000000000002'),
  'analyst',
  'Second organization stores Analyst membership role independently'
);

SELECT throws_ok(
  $$SELECT public.pri_update_org_member_role_atomic(
    '93100000-0000-0000-0000-000000000003'::uuid,
    931001,
    (SELECT id FROM public.organization_members WHERE organization_id=931001 AND user_id='93100000-0000-0000-0000-000000000002'),
    (SELECT id FROM public.roles WHERE organization_id=931001 AND slug='employee')
  )$$,
  '42501',
  NULL,
  'A non-Owner member cannot change organization roles'
);

SELECT * FROM finish();
ROLLBACK;
