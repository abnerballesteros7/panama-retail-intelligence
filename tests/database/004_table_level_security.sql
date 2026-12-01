BEGIN;

SELECT plan(18);

-- =========================================================
-- FIXTURES: una organización con cuatro roles y otra sucursal
-- =========================================================

INSERT INTO auth.users (id)
VALUES
    ('94000000-0000-0000-0000-000000000001'),
    ('94000000-0000-0000-0000-000000000002'),
    ('94000000-0000-0000-0000-000000000003'),
    ('94000000-0000-0000-0000-000000000004'),
    ('94000000-0000-0000-0000-000000000005');

INSERT INTO public.organizations (
    id, name, slug, is_active, subscription_plan
)
VALUES
    (940001, 'PRI Table Security Test', 'pri-table-security-test', true, 'free'),
    (940002, 'PRI Foreign Tenant Test', 'pri-foreign-tenant-test', true, 'free');

-- La inserción de organizaciones crea sus roles predeterminados.
INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('94000000-0000-0000-0000-000000000001', 'PRI Table Owner', 'owner', true),
    ('94000000-0000-0000-0000-000000000002', 'PRI Table Manager', 'manager', true),
    ('94000000-0000-0000-0000-000000000003', 'PRI Table Analyst', 'analyst', true),
    ('94000000-0000-0000-0000-000000000004', 'PRI Table Employee', 'employee', true),
    ('94000000-0000-0000-0000-000000000005', 'PRI Table Super Admin', 'super_admin', true);

INSERT INTO public.organization_members (
    organization_id, user_id, role_id, is_active
)
SELECT
    940001,
    u.user_id,
    r.id,
    true
FROM (
    VALUES
        ('94000000-0000-0000-0000-000000000001'::uuid, 'owner'::text),
        ('94000000-0000-0000-0000-000000000002'::uuid, 'manager'::text),
        ('94000000-0000-0000-0000-000000000003'::uuid, 'analyst'::text),
        ('94000000-0000-0000-0000-000000000004'::uuid, 'employee'::text)
) AS u(user_id, role_slug)
JOIN public.roles r
  ON r.organization_id = 940001
 AND r.slug = u.role_slug;

INSERT INTO public."Supermarkets" (
    id, organization_id, name, slug, is_active
)
VALUES
    (940001, 940001, 'PRI Table Test Branch A', 'pri-table-test-a', true),
    (940002, 940002, 'PRI Table Test Branch B', 'pri-table-test-b', true);

-- Manager, Analyst y Employee solo tienen acceso explícito a la sucursal A.
INSERT INTO public.user_supermarket_access (
    user_id, supermarket_id, is_active
)
VALUES
    ('94000000-0000-0000-0000-000000000002', 940001, true),
    ('94000000-0000-0000-0000-000000000003', 940001, true),
    ('94000000-0000-0000-0000-000000000004', 940001, true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES
    (940101, 940001, 'PRI-SEC-A-001', 'Producto de sucursal A', true),
    (940102, 940002, 'PRI-SEC-B-001', 'Producto de sucursal B', true);

INSERT INTO public.sales (
    id, supermarket_id, sold_at, total_amount, source
)
VALUES
    (940201, 940001, now(), 25.00, 'security_test');

INSERT INTO public.audit_logs (
    supermarket_id, user_id, action, table_name, record_id
)
VALUES (
    940001,
    '94000000-0000-0000-0000-000000000002',
    'TEST',
    'security_fixture',
    '940001'
);

INSERT INTO public.pri_ai_settings (id, model, updated_by)
VALUES (1, 'gemini-3.8-flash', '94000000-0000-0000-0000-000000000005');

-- =========================================================
-- MANAGER: lectura y escritura operativa dentro de su sucursal
-- =========================================================

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '94000000-0000-0000-0000-000000000002',
    true
);

SELECT is(
    (SELECT count(*) FROM public.products WHERE id = 940101),
    1::bigint,
    'Manager puede consultar productos de su sucursal'
);

SELECT is(
    (SELECT count(*) FROM public.products WHERE id = 940102),
    0::bigint,
    'Manager no puede consultar productos de otra organización'
);

SELECT lives_ok(
    $$INSERT INTO public.products (id, supermarket_id, sku, name)
      VALUES (940103, 940001, 'PRI-SEC-A-002', 'Producto creado por Manager')$$,
    'Manager puede crear productos en su sucursal'
);

SELECT throws_ok(
    $$UPDATE public.products
      SET supermarket_id = 940002
      WHERE id = 940101$$,
    '42501',
    NULL,
    'Manager no puede trasladar un producto a otra organización'
);

SELECT is(
    (SELECT count(*) FROM public.sales WHERE id = 940201),
    1::bigint,
    'Manager puede consultar ventas de su sucursal'
);

SELECT lives_ok(
    $$INSERT INTO public.sales (id, supermarket_id, sold_at, total_amount, source)
      VALUES (940202, 940001, now(), 10.00, 'security_test')$$,
    'Manager puede registrar ventas en su sucursal'
);

-- =========================================================
-- ANALYST: lectura permitida, escritura operativa denegada
-- =========================================================

SELECT set_config(
    'request.jwt.claim.sub',
    '94000000-0000-0000-0000-000000000003',
    true
);

SELECT is(
    (SELECT count(*) FROM public.products WHERE id = 940101),
    1::bigint,
    'Analyst puede consultar productos de su sucursal'
);

SELECT throws_ok(
    $$INSERT INTO public.products (id, supermarket_id, sku, name)
      VALUES (940104, 940001, 'PRI-SEC-AN-001', 'Producto no autorizado')$$,
    '42501',
    NULL,
    'Analyst no puede crear productos'
);

-- =========================================================
-- EMPLOYEE: no puede registrar ventas
-- =========================================================

SELECT set_config(
    'request.jwt.claim.sub',
    '94000000-0000-0000-0000-000000000004',
    true
);

SELECT throws_ok(
    $$INSERT INTO public.sales (id, supermarket_id, sold_at, total_amount, source)
      VALUES (940203, 940001, now(), 5.00, 'security_test')$$,
    '42501',
    NULL,
    'Employee no puede registrar ventas'
);

-- =========================================================
-- OWNER: no puede leer auditoría global ni administrar cuentas
-- =========================================================

SELECT set_config(
    'request.jwt.claim.sub',
    '94000000-0000-0000-0000-000000000001',
    true
);

SELECT is(
    (SELECT count(*) FROM public.audit_logs),
    0::bigint,
    'Owner no puede consultar los registros globales de auditoría'
);

-- El CTE de modificación debe estar en el nivel superior de la sentencia.
WITH changed AS (
    UPDATE public.profiles
       SET full_name = 'Cambio no autorizado'
     WHERE id = '94000000-0000-0000-0000-000000000002'
    RETURNING id
)
SELECT is(
    (SELECT count(*) FROM changed),
    0::bigint,
    'Owner no puede modificar perfiles de usuario'
);

WITH changed AS (
    UPDATE public.pri_ai_settings
       SET model = 'gemini-3.5-flash-lite',
           updated_by = auth.uid()
    RETURNING id
)
SELECT is(
    (SELECT count(*) FROM changed),
    0::bigint,
    'Owner no puede modificar la configuración global de PRI AI'
);

-- =========================================================
-- GRANTS: anon y el ledger de inventario
-- =========================================================

SELECT ok(
    NOT has_table_privilege('anon', 'public.products', 'SELECT'),
    'anon no tiene permiso SQL SELECT sobre productos'
);

SELECT ok(
    NOT has_table_privilege('anon', 'public.products', 'INSERT'),
    'anon no tiene permiso SQL INSERT sobre productos'
);

SELECT ok(
    NOT has_table_privilege('authenticated', 'public.inventory_movements', 'UPDATE'),
    'authenticated no tiene permiso SQL UPDATE sobre el ledger de inventario'
);

SELECT ok(
    NOT has_table_privilege('authenticated', 'public.inventory_movements', 'DELETE'),
    'authenticated no tiene permiso SQL DELETE sobre el ledger de inventario'
);

-- =========================================================
-- SUPER ADMIN: acceso global reservado
-- =========================================================

SELECT set_config(
    'request.jwt.claim.sub',
    '94000000-0000-0000-0000-000000000005',
    true
);

SELECT ok(
    (SELECT count(*) FROM public.audit_logs) >= 1,
    'Super Admin puede consultar los registros de auditoría'
);

WITH changed AS (
    UPDATE public.pri_ai_settings
       SET model = 'gemini-3.5-flash-lite',
           updated_by = auth.uid()
    RETURNING id
)
SELECT is(
    (SELECT count(*) FROM changed),
    1::bigint,
    'Super Admin puede modificar la configuración global de PRI AI'
);

SELECT * FROM finish();

ROLLBACK;
