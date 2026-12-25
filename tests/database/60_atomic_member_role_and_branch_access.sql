BEGIN;

SELECT plan(12);

INSERT INTO auth.users (id)
VALUES
  ('93200000-0000-0000-0000-000000000001'),
  ('93200000-0000-0000-0000-000000000002'),
  ('93200000-0000-0000-0000-000000000003');

INSERT INTO public.organizations (id,name,slug,is_active,subscription_plan)
VALUES
  (932001,'PRI Atomic Access A','pri-atomic-access-a',true,'free'),
  (932002,'PRI Atomic Access B','pri-atomic-access-b',true,'free');

INSERT INTO public."Supermarkets" (id,organization_id,name,slug,is_active)
VALUES
  (932001,932001,'PRI Atomic Branch A1','pri-atomic-a1',true),
  (932002,932001,'PRI Atomic Branch A2','pri-atomic-a2',true),
  (932003,932002,'PRI Atomic Branch B1','pri-atomic-b1',true);

INSERT INTO public.profiles (id,full_name,role,is_active)
VALUES
  ('93200000-0000-0000-0000-000000000001','PRI Atomic Owner','employee',true),
  ('93200000-0000-0000-0000-000000000002','PRI Atomic Target','employee',true),
  ('93200000-0000-0000-0000-000000000003','PRI Atomic Manager','employee',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 932001,'93200000-0000-0000-0000-000000000001','owner',r.id,true
FROM public.roles r WHERE r.organization_id=932001 AND r.slug='owner';

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 932001,'93200000-0000-0000-0000-000000000002','employee',r.id,true
FROM public.roles r WHERE r.organization_id=932001 AND r.slug='employee';

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 932002,'93200000-0000-0000-0000-000000000002','analyst',r.id,true
FROM public.roles r WHERE r.organization_id=932002 AND r.slug='analyst';

INSERT INTO public.organization_members (organization_id,user_id,role,role_id,is_active)
SELECT 932001,'93200000-0000-0000-0000-000000000003','manager',r.id,true
FROM public.roles r WHERE r.organization_id=932001 AND r.slug='manager';

INSERT INTO public.user_supermarket_access(user_id,supermarket_id,is_active)
VALUES
  ('93200000-0000-0000-0000-000000000002',932001,true),
  ('93200000-0000-0000-0000-000000000002',932003,true);

SELECT ok(
  to_regprocedure('public.pri_update_org_member_access_atomic(uuid,bigint,bigint,text,bigint,bigint[])') IS NOT NULL,
  'Existe la RPC atómica para nombre, rol y sucursales'
);

SELECT ok(
  NOT has_function_privilege('anon','public.pri_update_org_member_access_atomic(uuid,bigint,bigint,text,bigint,bigint[])','EXECUTE')
  AND NOT has_function_privilege('authenticated','public.pri_update_org_member_access_atomic(uuid,bigint,bigint,text,bigint,bigint[])','EXECUTE')
  AND has_function_privilege('service_role','public.pri_update_org_member_access_atomic(uuid,bigint,bigint,text,bigint,bigint[])','EXECUTE'),
  'Solo service_role puede ejecutar la RPC atómica'
);

SELECT lives_ok(
  $$SELECT public.pri_update_org_member_access_atomic(
    '93200000-0000-0000-0000-000000000001'::uuid,
    932001,
    (SELECT id FROM public.organization_members WHERE organization_id=932001 AND user_id='93200000-0000-0000-0000-000000000002'),
    'Nombre actualizado',
    (SELECT id FROM public.roles WHERE organization_id=932001 AND slug='manager'),
    ARRAY[932002]::bigint[]
  )$$,
  'Owner puede actualizar nombre, rol y sucursales en una sola operación'
);

SELECT is(
  (SELECT role FROM public.organization_members WHERE organization_id=932001 AND user_id='93200000-0000-0000-0000-000000000002'),
  'manager',
  'El rol Manager queda guardado en la membresía de la organización'
);

SELECT is(
  (SELECT role FROM public.profiles WHERE id='93200000-0000-0000-0000-000000000002'),
  'employee',
  'La identidad global permanece employee'
);

SELECT is(
  (SELECT full_name FROM public.profiles WHERE id='93200000-0000-0000-0000-000000000002'),
  'Nombre actualizado',
  'El nombre se actualiza dentro de la misma transacción'
);

SELECT is(
  (SELECT is_active FROM public.user_supermarket_access WHERE user_id='93200000-0000-0000-0000-000000000002' AND supermarket_id=932001),
  false,
  'Se desactiva la sucursal anterior dentro de la organización'
);

SELECT is(
  (SELECT is_active FROM public.user_supermarket_access WHERE user_id='93200000-0000-0000-0000-000000000002' AND supermarket_id=932002),
  true,
  'Se activa la nueva sucursal asignada'
);

SELECT is(
  (SELECT is_active FROM public.user_supermarket_access WHERE user_id='93200000-0000-0000-0000-000000000002' AND supermarket_id=932003),
  true,
  'La asignación de otra organización permanece intacta'
);

SELECT throws_ok(
  $$SELECT public.pri_update_org_member_access_atomic(
    '93200000-0000-0000-0000-000000000003'::uuid,
    932001,
    (SELECT id FROM public.organization_members WHERE organization_id=932001 AND user_id='93200000-0000-0000-0000-000000000002'),
    'Intento de Manager',
    (SELECT id FROM public.roles WHERE organization_id=932001 AND slug='analyst'),
    ARRAY[932001]::bigint[]
  )$$,
  '42501',
  NULL,
  'Manager no puede editar miembros ni cambiar roles'
);

SELECT throws_ok(
  $$SELECT public.pri_update_org_member_access_atomic(
    '93200000-0000-0000-0000-000000000001'::uuid,
    932001,
    (SELECT id FROM public.organization_members WHERE organization_id=932001 AND user_id='93200000-0000-0000-0000-000000000002'),
    'Intento de Owner',
    (SELECT id FROM public.roles WHERE organization_id=932001 AND slug='owner'),
    '{}'::bigint[]
  )$$,
  '42501',
  NULL,
  'Owner no puede conceder el rol Owner a otro usuario'
);


SELECT throws_ok(
  $$SELECT public.pri_update_org_member_access_atomic(
    '93200000-0000-0000-0000-000000000001'::uuid,
    932001,
    (SELECT id FROM public.organization_members WHERE organization_id=932001 AND user_id='93200000-0000-0000-0000-000000000002'),
    'Sin sucursal',
    (SELECT id FROM public.roles WHERE organization_id=932001 AND slug='manager'),
    '{}'::bigint[]
  )$$,
  'P0001',
  NULL,
  'Un rol operativo no puede quedar sin sucursales asignadas'
);

SELECT * FROM finish();
ROLLBACK;
