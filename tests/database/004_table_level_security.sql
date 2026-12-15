BEGIN;

SELECT plan(76);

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
    ('94000000-0000-0000-0000-000000000001', 'PRI Table Owner', 'employee', true),
    ('94000000-0000-0000-0000-000000000002', 'PRI Table Manager', 'employee', true),
    ('94000000-0000-0000-0000-000000000003', 'PRI Table Analyst', 'employee', true),
    ('94000000-0000-0000-0000-000000000004', 'PRI Table Employee', 'employee', true),
    ('94000000-0000-0000-0000-000000000005', 'PRI Table Super Admin', 'super_admin', true)
ON CONFLICT (id) DO UPDATE
SET full_name=EXCLUDED.full_name,
    role=CASE WHEN EXCLUDED.id='94000000-0000-0000-0000-000000000005'::uuid
              THEN 'super_admin' ELSE 'employee' END,
    is_active=true;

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
VALUES (1, '@cf/qwen/qwen3.8-27b', '94000000-0000-0000-0000-000000000005')
ON CONFLICT (id) DO UPDATE
SET model=EXCLUDED.model, updated_by=EXCLUDED.updated_by;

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

SELECT lives_ok(
    $$UPDATE public.products
         SET name = 'Producto actualizado por Manager'
       WHERE id = 940101$$,
    'Manager puede actualizar productos de su sucursal'
);

SELECT is(
    (SELECT name FROM public.products WHERE id = 940101),
    'Producto actualizado por Manager',
    'El cambio autorizado del producto queda guardado'
);

SELECT lives_ok(
    $$DELETE FROM public.products WHERE id = 940103$$,
    'Manager puede eliminar un producto de su sucursal'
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

SELECT lives_ok(
    $$UPDATE public.sales
         SET total_amount = 12.50
       WHERE id = 940202$$,
    'Manager puede actualizar ventas de su sucursal'
);

SELECT is(
    (SELECT total_amount FROM public.sales WHERE id = 940202),
    12.50::numeric,
    'El cambio autorizado de la venta queda guardado'
);

SELECT lives_ok(
    $$DELETE FROM public.sales WHERE id = 940202$$,
    'Manager puede eliminar una venta de su sucursal'
);

-- Las líneas deben pertenecer simultáneamente a la sucursal de la venta
-- y a la sucursal del producto.
SELECT lives_ok(
    $$INSERT INTO public.sale_items
        (id, sale_id, product_id, quantity, unit_price, discount, supermarket_id)
      VALUES (940301, 940201, 940101, 2, 3.50, 0, 940001)$$,
    'Manager puede agregar una línea con venta y producto de la misma sucursal'
);

SELECT throws_ok(
    $$INSERT INTO public.sale_items
        (id, sale_id, product_id, quantity, unit_price, discount, supermarket_id)
      VALUES (940302, 940201, 940102, 1, 4.00, 0, 940001)$$,
    'P0001',
    'La sucursal del artículo, la venta y el producto deben coincidir',
    'Se rechaza una línea que mezcla venta y producto de organizaciones distintas'
);

-- =========================================================
-- INVENTORY: ledger append-only y sincronización de existencias
-- =========================================================

SELECT lives_ok(
    $$INSERT INTO public.inventory_movements (
        supermarket_id, product_id, movement_type, quantity_delta,
        stock_before, stock_after, reason, created_by
    )
    VALUES (
        940001, 940101, 'entry', 5,
        999, 1004, 'Entrada de prueba', '94000000-0000-0000-0000-000000000005'
    )$$,
    'Manager puede registrar una entrada de inventario'
);

SELECT is(
    (SELECT stock_quantity FROM public.inventory
      WHERE supermarket_id = 940001 AND product_id = 940101),
    5::numeric,
    'La entrada incrementa el inventario de forma atómica'
);

SELECT is(
    (SELECT created_by FROM public.inventory_movements
      WHERE supermarket_id = 940001 AND product_id = 940101
      ORDER BY id DESC LIMIT 1),
    '94000000-0000-0000-0000-000000000002'::uuid,
    'El trigger reemplaza el actor falsificado por auth.uid()'
);

SELECT is(
    (SELECT count(*) FROM public.inventory_movements
      WHERE supermarket_id = 940001
        AND product_id = 940101
        AND movement_type = 'entry'
        AND quantity_delta = 5
        AND stock_before = 0
        AND stock_after = 5),
    1::bigint,
    'El ledger calcula stock_before y stock_after sin aceptar valores falsificados'
);

SELECT lives_ok(
    $$INSERT INTO public.inventory_movements (
        supermarket_id, product_id, movement_type, quantity_delta, reason
    )
    VALUES (940001, 940101, 'exit', -2, 'Salida de prueba')$$,
    'Manager puede registrar una salida de inventario'
);

SELECT is(
    (SELECT stock_quantity FROM public.inventory
      WHERE supermarket_id = 940001 AND product_id = 940101),
    3::numeric,
    'La salida reduce el inventario de forma atómica'
);

SELECT throws_ok(
    $$INSERT INTO public.inventory_movements (
        supermarket_id, product_id, movement_type, quantity_delta, reason
    )
    VALUES (940001, 940101, 'exit', -10, 'Salida excede existencia')$$,
    'P0001',
    'Inventory movement would result in negative stock',
    'Se rechaza una salida que produciría inventario negativo'
);

SELECT throws_ok(
    $$INSERT INTO public.inventory_movements (
        supermarket_id, product_id, movement_type, quantity_delta, reason
    )
    VALUES (940001, 940102, 'entry', 1, 'Producto otra sucursal')$$,
    'P0001',
    'El producto no pertenece a este supermercado',
    'No se puede registrar un movimiento con producto de otra sucursal'
);

SELECT lives_ok(
    $$UPDATE public.inventory
       SET stock_quantity = 4
     WHERE supermarket_id = 940001 AND product_id = 940101$$,
    'Un ajuste directo autorizado de inventario se registra automáticamente'
);

SELECT is(
    (SELECT count(*) FROM public.inventory_movements
      WHERE supermarket_id = 940001
        AND product_id = 940101
        AND movement_type = 'adjustment'
        AND quantity_delta = 1
        AND stock_before = 3
        AND stock_after = 4),
    1::bigint,
    'El trigger registra en el ledger el ajuste directo de existencias'
);

-- =========================================================
-- PRICES AND IMPORTS: aislamiento por sucursal y permisos
-- =========================================================

SELECT lives_ok(
$$INSERT INTO public.price_history
        (supermarket_id, product_id, price, source)
      VALUES (940001, 940101, 4.25, 'security_test')$$,
    'Manager puede registrar un precio para un producto de su sucursal'
);

SELECT throws_ok(
$$INSERT INTO public.price_history
        (supermarket_id, product_id, price, source)
      VALUES (940001, 940102, 8.50, 'security_test')$$,
    'P0001',
    'El producto no pertenece a este supermercado',
    'Se rechaza un precio cuyo producto pertenece a otra sucursal'
);

SELECT lives_ok(
$$INSERT INTO public.csv_imports
        (supermarket_id, uploaded_by, file_name, import_type, status)
      VALUES (940001, auth.uid(), 'manager-prices.csv', 'prices', 'pending')$$,
    'Manager puede registrar una importación para su sucursal'
);

SELECT lives_ok(
$$UPDATE public.csv_imports
       SET status = 'processing'
     WHERE supermarket_id = 940001
       AND file_name = 'manager-prices.csv'$$,
    'Manager puede actualizar el estado de su propia importación'
);

SELECT throws_ok(
$$INSERT INTO public.csv_imports
        (supermarket_id, uploaded_by, file_name, import_type, status)
      VALUES (940002, auth.uid(), 'foreign-import.csv', 'prices', 'pending')$$,
    '42501',
    NULL,
    'Manager no puede crear importaciones para otra organización'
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

SELECT throws_ok(
$$INSERT INTO public.price_history
        (supermarket_id, product_id, price, source)
      VALUES (940001, 940101, 5.00, 'security_test')$$,
    '42501',
    NULL,
    'Analyst no puede registrar precios'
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
-- NEGATIVE WRITE MATRIX: Analyst and Employee cannot UPDATE/DELETE
-- =========================================================

-- Analyst: UPDATE and DELETE must affect zero rows across operational tables
SELECT set_config('request.jwt.claim.sub', '94000000-0000-0000-0000-000000000003', true);

WITH changed AS (
    UPDATE public.products SET name = name WHERE id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Analyst no puede actualizar products');

WITH changed AS (
    DELETE FROM public.products WHERE id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Analyst no puede eliminar products');

WITH changed AS (
    UPDATE public.sales SET total_amount = total_amount WHERE id = 940201 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Analyst no puede actualizar sales');

WITH changed AS (
    DELETE FROM public.sales WHERE id = 940201 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Analyst no puede eliminar sales');

WITH changed AS (
    UPDATE public.inventory SET stock_quantity = stock_quantity WHERE supermarket_id = 940001 AND product_id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Analyst no puede actualizar inventory');

WITH changed AS (
    DELETE FROM public.inventory WHERE supermarket_id = 940001 AND product_id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Analyst no puede eliminar inventory');

WITH changed AS (
    UPDATE public.price_history SET price = price WHERE supermarket_id = 940001 AND product_id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Analyst no puede actualizar price_history');

WITH changed AS (
    DELETE FROM public.price_history WHERE supermarket_id = 940001 AND product_id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Analyst no puede eliminar price_history');

WITH changed AS (
    UPDATE public.csv_imports SET status = status WHERE supermarket_id = 940001 AND file_name = 'manager-prices.csv' RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Analyst no puede actualizar csv_imports');


-- Employee: UPDATE and DELETE must affect zero rows across operational tables
SELECT set_config('request.jwt.claim.sub', '94000000-0000-0000-0000-000000000004', true);

WITH changed AS (
    UPDATE public.products SET name = name WHERE id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Employee no puede actualizar products');

WITH changed AS (
    DELETE FROM public.products WHERE id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Employee no puede eliminar products');

WITH changed AS (
    UPDATE public.sales SET total_amount = total_amount WHERE id = 940201 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Employee no puede actualizar sales');

WITH changed AS (
    DELETE FROM public.sales WHERE id = 940201 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Employee no puede eliminar sales');

WITH changed AS (
    UPDATE public.inventory SET stock_quantity = stock_quantity WHERE supermarket_id = 940001 AND product_id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Employee no puede actualizar inventory');

WITH changed AS (
    DELETE FROM public.inventory WHERE supermarket_id = 940001 AND product_id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Employee no puede eliminar inventory');

WITH changed AS (
    UPDATE public.price_history SET price = price WHERE supermarket_id = 940001 AND product_id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Employee no puede actualizar price_history');

WITH changed AS (
    DELETE FROM public.price_history WHERE supermarket_id = 940001 AND product_id = 940101 RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Employee no puede eliminar price_history');

WITH changed AS (
    UPDATE public.csv_imports SET status = status WHERE supermarket_id = 940001 AND file_name = 'manager-prices.csv' RETURNING 1
)
SELECT is((SELECT count(*) FROM changed), 0::bigint,
    'Employee no puede actualizar csv_imports');


-- =========================================================
-- OWNER: auditoría restringida y solicitudes de acceso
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
       SET model = '@cf/qwen/qwen3.8-27b',
           updated_by = auth.uid()
    RETURNING id
)
SELECT is(
    (SELECT count(*) FROM changed),
    0::bigint,
    'Owner no puede modificar la configuración global de PRI AI'
);

-- El trigger debe normalizar los datos y sobrescribir cualquier intento
-- de falsificar al solicitante o presentar la solicitud como aprobada.
WITH created AS (
    INSERT INTO public.user_access_requests (
        organization_id,
        branch_id,
        requested_by,
        full_name,
        email,
        requested_role_id,
        status,
        reviewed_by,
        reviewed_at,
        review_note,
        processed_auth_user_id
    )
    VALUES (
        940001,
        940001,
        '94000000-0000-0000-0000-000000000005',
        '  Empleado de Prueba  ',
        '  NUEVO.EMPLEADO@EXAMPLE.COM ',
        (SELECT id FROM public.roles
          WHERE organization_id = 940001 AND slug = 'employee'),
        'approved',
        '94000000-0000-0000-0000-000000000005',
        now(),
        'No debe conservarse',
        '94000000-0000-0000-0000-000000000005'
    )
    RETURNING requested_by, full_name, email, status,
              reviewed_by, reviewed_at, review_note, processed_auth_user_id
)
SELECT is(
    (SELECT count(*) FROM created
      WHERE requested_by = '94000000-0000-0000-0000-000000000001'
        AND full_name = 'Empleado de Prueba'
        AND email = 'nuevo.empleado@example.com'
        AND status = 'pending'
        AND reviewed_by IS NULL
        AND reviewed_at IS NULL
        AND review_note IS NULL
        AND processed_auth_user_id IS NULL),
    1::bigint,
    'Owner crea solicitud y el trigger normaliza y fuerza el estado pending'
);

SELECT throws_ok(
    $$INSERT INTO public.user_access_requests
        (organization_id, branch_id, requested_by, full_name, email, requested_role_id)
      VALUES (
        940001, 940002, auth.uid(), 'Solicitud inválida',
        'branch.invalid@example.com',
        (SELECT id FROM public.roles
          WHERE organization_id = 940001 AND slug = 'employee')
      )$$,
    'P0001',
    'The selected branch is not active in this organization.',
    'Owner no puede solicitar acceso a una sucursal de otra organización'
);

SELECT throws_ok(
    $body$INSERT INTO public.user_access_requests
        (organization_id, branch_id, requested_by, full_name, email, requested_role_id)
      VALUES (
        940001, 940001, auth.uid(), 'Solicitud inválida',
        'role.invalid@example.com',
        (SELECT id FROM public.roles
          WHERE organization_id = 940001 AND slug = 'owner')
      )$body$,
    'P0001',
    'Only Manager, Analyst, or Employee roles may be requested.',
    'Owner no puede solicitar la asignación del rol Owner'
);

-- Segunda solicitud para validar el camino de rechazo por Super Admin.
INSERT INTO public.user_access_requests (
    organization_id, branch_id, full_name, email, requested_role_id
)
VALUES (
    940001,
    940001,
    'Colaborador para rechazo',
    'rechazo@example.com',
    (SELECT id FROM public.roles
      WHERE organization_id = 940001 AND slug = 'employee')
);

-- =========================================================
-- MANAGER: no puede crear ni consultar solicitudes de acceso
-- =========================================================

SELECT set_config(
    'request.jwt.claim.sub',
    '94000000-0000-0000-0000-000000000002',
    true
);

SELECT is(
    (SELECT count(*) FROM public.user_access_requests),
    0::bigint,
    'Manager no puede consultar solicitudes de acceso de la organización'
);

SELECT throws_ok(
    $$INSERT INTO public.user_access_requests
        (organization_id, branch_id, requested_by, full_name, email, requested_role_id)
      VALUES (
        940001, 940001, auth.uid(), 'Solicitud de Manager',
        'manager.request@example.com',
        (SELECT id FROM public.roles
          WHERE organization_id = 940001 AND slug = 'employee')
      )$$,
    'P0001',
    'You are not authorized to request access for this organization.',
    'Manager no puede crear solicitudes de acceso reservadas al Owner'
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

SELECT ok(
    NOT has_table_privilege('authenticated', 'public.user_access_requests', 'UPDATE'),
    'authenticated no tiene permiso SQL UPDATE sobre solicitudes de acceso'
);

SELECT ok(
    NOT has_table_privilege('authenticated', 'public.user_access_requests', 'DELETE'),
    'authenticated no tiene permiso SQL DELETE sobre solicitudes de acceso'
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
       SET model = '@cf/qwen/qwen3.8-27b',
           updated_by = auth.uid()
    RETURNING id
)
SELECT is(
    (SELECT count(*) FROM changed),
    1::bigint,
    'Super Admin puede modificar la configuración global de PRI AI'
);

-- El service_role es el canal exclusivo de la aplicación para registrar
-- decisiones del Super Admin después de validar su sesión en Python.
SET LOCAL ROLE service_role;
SELECT set_config('request.jwt.claims', '{"role":"service_role"}', true);

SELECT is(
    public.claim_user_access_request(
        (SELECT id FROM public.user_access_requests
          WHERE email = 'nuevo.empleado@example.com'
            AND status = 'pending')
    ),
    true,
    'El flujo privilegiado reclama atómicamente una solicitud pendiente'
);

SELECT is(
    public.claim_user_access_request(
        (SELECT id FROM public.user_access_requests
          WHERE email = 'nuevo.empleado@example.com')
    ),
    false,
    'Una segunda aprobación no puede reclamar una solicitud ya procesada'
);

SELECT is(
    public.reopen_user_access_request_if_no_auth_user(
        (SELECT id FROM public.user_access_requests
          WHERE email = 'nuevo.empleado@example.com')
    ),
    true,
    'Una solicitud bloqueada vuelve a pendientes si no existe cuenta Auth'
);

SELECT is(
    public.claim_user_access_request(
        (SELECT id FROM public.user_access_requests
          WHERE email = 'nuevo.empleado@example.com')
    ),
    true,
    'La solicitud recuperada puede reservarse de nuevo de forma atómica'
);

-- The isolated fixture simulates account creation through the database owner;
-- production Auth users are created through the Auth Admin API, not by service_role SQL.
RESET ROLE;
INSERT INTO auth.users (id, email)
VALUES ('94000000-0000-0000-0000-000000000006', 'nuevo.empleado@example.com');
SET LOCAL ROLE service_role;

SELECT is(
    public.reopen_user_access_request_if_no_auth_user(
        (SELECT id FROM public.user_access_requests
          WHERE email = 'nuevo.empleado@example.com')
    ),
    false,
    'La recuperación no libera la solicitud si ya existe una cuenta Auth'
);

WITH changed AS (
    UPDATE public.user_access_requests
       SET status = 'approved',
           reviewed_by = auth.uid(),
           reviewed_at = now(),
           review_note = 'Aprobada en prueba aislada',
           processed_auth_user_id = '94000000-0000-0000-0000-000000000005'
     WHERE email = 'nuevo.empleado@example.com'
       AND status = 'processing'
    RETURNING id
)
SELECT is(
    (SELECT count(*) FROM changed),
    1::bigint,
    'La solicitud pendiente puede pasar a approved con la cuenta vinculada'
);

SELECT is(
    (SELECT count(*) FROM public.audit_logs
      WHERE supermarket_id = 940001
        AND table_name = 'user_access_requests'
        AND action = 'UPDATE'),
    4::bigint,
    'La reserva, recuperación, nueva reserva y aprobación generan eventos de auditoría'
);

WITH changed AS (
    UPDATE public.user_access_requests
       SET status = 'rejected',
           reviewed_by = auth.uid(),
           reviewed_at = now(),
           review_note = 'Rechazada en prueba aislada',
           processed_auth_user_id = NULL
     WHERE email = 'rechazo@example.com'
       AND status = 'pending'
    RETURNING id
)
SELECT is(
    (SELECT count(*) FROM changed),
    1::bigint,
    'La solicitud pendiente puede pasar a rejected por el Super Admin'
);

SELECT is(
    (SELECT count(*) FROM public.user_access_requests
      WHERE email = 'rechazo@example.com'
        AND status = 'rejected'
        AND reviewed_by = auth.uid()
        AND processed_auth_user_id IS NULL),
    1::bigint,
    'El rechazo conserva revisor y no vincula una cuenta Auth'
);

SELECT * FROM finish();

ROLLBACK;
