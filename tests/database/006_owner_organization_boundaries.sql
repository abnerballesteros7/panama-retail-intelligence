BEGIN;

SELECT plan(23);

-- Two organizations with separate Owners, default roles and branches.
INSERT INTO auth.users (id)
VALUES
    ('96000000-0000-0000-0000-000000000001'),
    ('96000000-0000-0000-0000-000000000002'),
    ('96000000-0000-0000-0000-000000000003');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (960001, 'PRI Owner Admin A', 'pri-owner-admin-a', true, 'free'),
    (960002, 'PRI Owner Admin B', 'pri-owner-admin-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('96000000-0000-0000-0000-000000000001', 'PRI Owner A', 'employee', true),
    ('96000000-0000-0000-0000-000000000002', 'PRI Owner B', 'employee', true),
    ('96000000-0000-0000-0000-000000000003', 'PRI Super Admin', 'super_admin', true)
ON CONFLICT (id) DO UPDATE
SET full_name=EXCLUDED.full_name,
    role=CASE WHEN EXCLUDED.id='96000000-0000-0000-0000-000000000003'::uuid
              THEN 'super_admin' ELSE 'employee' END,
    is_active=true;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT o.id, u.user_id, r.id, true
FROM (
    VALUES
        (960001::bigint, '96000000-0000-0000-0000-000000000001'::uuid),
        (960002::bigint, '96000000-0000-0000-0000-000000000002'::uuid)
) AS u(organization_id, user_id)
JOIN public.organizations o ON o.id = u.organization_id
JOIN public.roles r ON r.organization_id = o.id AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (960001, 960001, 'PRI Owner Branch A', 'pri-owner-branch-a', true),
    (960002, 960002, 'PRI Owner Branch B', 'pri-owner-branch-b', true);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '96000000-0000-0000-0000-000000000001',
    true
);

-- Organization and branch administration stays inside the Owner's tenant.
WITH changed AS (
    UPDATE public.organizations
       SET name = 'PRI Owner Admin A Updated'
     WHERE id = 960001
    RETURNING id
)
SELECT is((SELECT count(*) FROM changed), 1::bigint,
    'Owner puede actualizar su propia organización');

SELECT is(
    (SELECT name FROM public.organizations WHERE id = 960001),
    'PRI Owner Admin A Updated',
    'El cambio autorizado de organización queda guardado'
);

WITH changed AS (
    UPDATE public.organizations
       SET name = 'Cambio cruzado no permitido'
     WHERE id = 960002
    RETURNING id
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Owner no puede modificar otra organización');

SELECT is(
    (SELECT count(*) FROM public."Supermarkets" WHERE id = 960002),
    0::bigint,
    'Owner no puede consultar sucursales de otra organización'
);

SELECT lives_ok(
    $$INSERT INTO public."Supermarkets"
        (id, organization_id, name, slug, is_active)
      VALUES (960003, 960001, 'PRI Owner Branch A2', 'pri-owner-branch-a2', true)$$,
    'Owner puede crear sucursales en su organización'
);

SELECT throws_ok(
    $$INSERT INTO public."Supermarkets"
        (id, organization_id, name, slug, is_active)
      VALUES (960004, 960002, 'PRI Foreign Branch', 'pri-owner-foreign-branch', true)$$,
    '42501',
    NULL,
    'Owner no puede crear sucursales en otra organización'
);

SELECT lives_ok(
    $$UPDATE public."Supermarkets"
         SET name = 'PRI Owner Branch A Renamed'
       WHERE id = 960001$$,
    'Owner puede actualizar una sucursal propia'
);

WITH changed AS (
    DELETE FROM public."Supermarkets" WHERE id = 960001 RETURNING id
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Owner no puede eliminar sucursales reservadas al Super Admin');

-- Owners may manage custom roles, but cannot create or alter system roles.
SELECT lives_ok(
    $$INSERT INTO public.roles
        (organization_id, name, slug, description, is_system)
      VALUES (960001, 'Supervisor personalizado', 'custom-supervisor',
              'Rol creado por Owner para pruebas', false)$$,
    'Owner puede crear roles personalizados en su organización'
);

SELECT lives_ok(
    $$UPDATE public.roles
         SET description = 'Descripción actualizada'
       WHERE organization_id = 960001
         AND slug = 'custom-supervisor'
         AND is_system = false$$,
    'Owner puede actualizar su rol personalizado'
);

SELECT lives_ok(
    $$INSERT INTO public.role_permissions (role_id, permission_id)
      SELECT r.id, p.id
        FROM public.roles r
        CROSS JOIN public.permissions p
       WHERE r.organization_id = 960001
         AND r.slug = 'custom-supervisor'
         AND p.permission_key = 'reports.read'$$,
    'Owner puede asignar permisos a un rol personalizado'
);

SELECT is(
    (SELECT count(*) FROM public.role_permissions rp
      JOIN public.roles r ON r.id = rp.role_id
      JOIN public.permissions p ON p.id = rp.permission_id
     WHERE r.organization_id = 960001
       AND r.slug = 'custom-supervisor'
       AND p.permission_key = 'reports.read'),
    1::bigint,
    'El permiso se vincula realmente al rol personalizado'
);

SELECT throws_ok(
    $$INSERT INTO public.roles
        (organization_id, name, slug, description, is_system)
      VALUES (960001, 'Sistema falso', 'fake-system-role',
              'No autorizado', true)$$,
    '42501',
    NULL,
    'Owner no puede crear roles del sistema'
);

WITH changed AS (
    UPDATE public.roles
       SET name = 'Owner intentó cambiar rol base'
     WHERE organization_id = 960001
       AND slug = 'manager'
       AND is_system = true
    RETURNING id
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Owner no puede modificar roles predeterminados del sistema');

SELECT throws_ok(
    $$INSERT INTO public.role_permissions (role_id, permission_id)
      SELECT r.id, p.id
        FROM public.roles r
        CROSS JOIN public.permissions p
       WHERE r.organization_id = 960001
         AND r.slug = 'manager'
         AND p.permission_key = 'reports.read'$$,
    '42501',
    NULL,
    'Owner no puede alterar los permisos de un rol del sistema'
);

-- Account creation, membership and branch assignment remain Super Admin duties.
SELECT throws_ok(
    $$INSERT INTO public.organizations (name, slug, is_active, subscription_plan)
      VALUES ('Owner no autorizado', 'owner-no-authorized-org', true, 'free')$$,
    '42501',
    NULL,
    'Owner no puede crear organizaciones'
);

WITH changed AS (
    UPDATE public.organization_members
       SET is_active = false
     WHERE organization_id = 960001
       AND user_id = '96000000-0000-0000-0000-000000000001'
    RETURNING id
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Owner no puede activar ni desactivar membresías de usuarios');

SELECT throws_ok(
    $$INSERT INTO public.user_supermarket_access
        (user_id, supermarket_id, is_active)
      VALUES ('96000000-0000-0000-0000-000000000002', 960001, true)$$,
    '42501',
    NULL,
    'Owner no puede asignar usuarios a sucursales');

SELECT throws_ok(
    $$INSERT INTO public.organization_members
        (organization_id, user_id, role_id, is_active)
      VALUES (
        960001,
        '96000000-0000-0000-0000-000000000002',
        (SELECT id FROM public.roles
          WHERE organization_id = 960001 AND slug = 'employee'),
        true
      )$$,
    '42501',
    NULL,
    'Owner no puede crear membresías ni administrar cuentas de usuario'
);

RESET ROLE;

-- Super Admin retains the platform-level account, organization and branch controls.
SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '96000000-0000-0000-0000-000000000003',
    true
);

SELECT lives_ok(
    $$INSERT INTO public.organizations
        (id, name, slug, is_active, subscription_plan)
      VALUES (960003, 'PRI Super Admin Created Org',
              'pri-super-admin-created-org', true, 'free')$$,
    'Super Admin puede crear organizaciones'
);

SELECT lives_ok(
    $$INSERT INTO public."Supermarkets"
        (id, organization_id, name, slug, is_active)
      VALUES (960005, 960003, 'PRI Super Admin Created Branch',
              'pri-super-admin-created-branch', true)$$,
    'Super Admin puede crear sucursales de una organización'
);

SELECT lives_ok(
    $$INSERT INTO public.organization_members
        (organization_id, user_id, role_id, is_active)
      VALUES (
        960003,
        '96000000-0000-0000-0000-000000000001',
        (SELECT id FROM public.roles
          WHERE organization_id = 960003 AND slug = 'employee'),
        true
      )$$,
    'Super Admin puede crear membresías y asignar roles'
);

SELECT lives_ok(
    $$INSERT INTO public.user_supermarket_access
        (user_id, supermarket_id, is_active)
      VALUES ('96000000-0000-0000-0000-000000000001', 960005, true)$$,
    'Super Admin puede asignar acceso a una sucursal'
);

SELECT * FROM finish();

ROLLBACK;
