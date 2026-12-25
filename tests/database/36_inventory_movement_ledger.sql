BEGIN;

SELECT plan(19);

INSERT INTO auth.users (id, email)
VALUES
    ('98000000-0000-0000-0000-000000000001', 'inventory.owner.a@example.test'),
    ('98000000-0000-0000-0000-000000000002', 'inventory.owner.b@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (980001, 'Inventory Tenant A', 'inventory-tenant-a', true, 'free'),
    (980002, 'Inventory Tenant B', 'inventory-tenant-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('98000000-0000-0000-0000-000000000001', 'Inventory Owner A', 'owner', true),
    ('98000000-0000-0000-0000-000000000002', 'Inventory Owner B', 'owner', true)
ON CONFLICT (id) DO UPDATE
SET full_name=EXCLUDED.full_name,
    role=EXCLUDED.role,
    is_active=EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 980001, '98000000-0000-0000-0000-000000000001'::uuid, r.id, true
  FROM public.roles r
 WHERE r.organization_id = 980001 AND r.slug = 'owner';

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 980002, '98000000-0000-0000-0000-000000000002'::uuid, r.id, true
  FROM public.roles r
 WHERE r.organization_id = 980002 AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (980001, 980001, 'Inventory Branch A', 'inventory-branch-a', true),
    (980002, 980002, 'Inventory Branch B', 'inventory-branch-b', true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES
    (980101, 980001, 'INV-A-001', 'Inventory Product A', true),
    (980201, 980002, 'INV-B-001', 'Inventory Product B', true);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000001',
    true
);

SELECT lives_ok(
    $$INSERT INTO public.inventory_movements (
        supermarket_id, product_id, movement_type, quantity_delta,
        reason, created_by
    ) VALUES (
        980001, 980101, 'entry', 10,
        'Recepción inicial de mercancía',
        '98000000-0000-0000-0000-000000000002'
    )$$,
    'Owner puede registrar una entrada y el trigger reemplaza el actor enviado'
);

SELECT is(
    (SELECT stock_quantity FROM public.inventory
      WHERE supermarket_id = 980001 AND product_id = 980101),
    10::numeric,
    'La entrada actualiza existencias en la misma transacción'
);

SELECT is(
    (SELECT stock_before FROM public.inventory_movements
      WHERE supermarket_id = 980001 AND product_id = 980101
      ORDER BY id LIMIT 1),
    0::numeric,
    'La entrada conserva el saldo anterior'
);

SELECT is(
    (SELECT stock_after FROM public.inventory_movements
      WHERE supermarket_id = 980001 AND product_id = 980101
      ORDER BY id LIMIT 1),
    10::numeric,
    'La entrada conserva el saldo posterior'
);

SELECT is(
    (SELECT created_by FROM public.inventory_movements
      WHERE supermarket_id = 980001 AND product_id = 980101
      ORDER BY id LIMIT 1),
    '98000000-0000-0000-0000-000000000001'::uuid,
    'El ledger atribuye el movimiento al usuario autenticado, no al actor falsificado'
);

SELECT lives_ok(
    $$INSERT INTO public.inventory_movements (
        supermarket_id, product_id, movement_type, quantity_delta, reason
    ) VALUES (
        980001, 980101, 'exit', -3, 'Salida para venta'
    )$$,
    'Owner puede registrar una salida con delta negativo'
);

SELECT is(
    (SELECT stock_quantity FROM public.inventory
      WHERE supermarket_id = 980001 AND product_id = 980101),
    7::numeric,
    'La salida descuenta existencias correctamente'
);

SELECT throws_ok(
    $$INSERT INTO public.inventory_movements (
        supermarket_id, product_id, movement_type, quantity_delta, reason
    ) VALUES (
        980001, 980101, 'exit', -8, 'Salida superior al saldo'
    )$$,
    'P0001',
    'Inventory movement would result in negative stock',
    'El sistema rechaza una salida que produciría inventario negativo'
);

SELECT is(
    (SELECT stock_quantity FROM public.inventory
      WHERE supermarket_id = 980001 AND product_id = 980101),
    7::numeric,
    'La salida rechazada no modifica el saldo'
);

SELECT is(
    (SELECT count(*) FROM public.inventory_movements
      WHERE supermarket_id = 980001 AND product_id = 980101),
    2::bigint,
    'La salida rechazada no deja un movimiento parcial'
);

SELECT lives_ok(
    $$UPDATE public.inventory
         SET stock_quantity = 9
       WHERE supermarket_id = 980001 AND product_id = 980101$$,
    'Un ajuste directo de existencias queda reflejado en el ledger'
);

SELECT is(
    (SELECT quantity_delta FROM public.inventory_movements
      WHERE supermarket_id = 980001 AND product_id = 980101
      ORDER BY id DESC LIMIT 1),
    2::numeric,
    'El ajuste directo registra la diferencia exacta'
);

SELECT is(
    (SELECT stock_before FROM public.inventory_movements
      WHERE supermarket_id = 980001 AND product_id = 980101
      ORDER BY id DESC LIMIT 1),
    7::numeric,
    'El ajuste directo conserva el saldo anterior'
);

SELECT is(
    (SELECT stock_after FROM public.inventory_movements
      WHERE supermarket_id = 980001 AND product_id = 980101
      ORDER BY id DESC LIMIT 1),
    9::numeric,
    'El ajuste directo conserva el saldo posterior'
);

SELECT is(
    (SELECT movement_type FROM public.inventory_movements
      WHERE supermarket_id = 980001 AND product_id = 980101
      ORDER BY id DESC LIMIT 1),
    'adjustment',
    'El cambio directo se registra como ajuste'
);

SELECT throws_ok(
    $$UPDATE public.inventory_movements
         SET reason = 'Intento de alterar historial'
       WHERE supermarket_id = 980001 AND product_id = 980101$$,
    '42501',
    NULL,
    'El ledger no permite modificar movimientos existentes'
);

SELECT throws_ok(
    $$DELETE FROM public.inventory_movements
       WHERE supermarket_id = 980001 AND product_id = 980101$$,
    '42501',
    NULL,
    'El ledger no permite eliminar movimientos existentes'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '98000000-0000-0000-0000-000000000002',
    true
);

SELECT is(
    (SELECT count(*) FROM public.inventory_movements
      WHERE supermarket_id = 980001),
    0::bigint,
    'Otro tenant no puede leer el ledger de la sucursal ajena'
);

SELECT throws_ok(
    $$INSERT INTO public.inventory_movements (
        supermarket_id, product_id, movement_type, quantity_delta, reason
    ) VALUES (
        980001, 980101, 'entry', 1, 'Movimiento cruzado no permitido'
    )$$,
    '42501',
    NULL,
    'Otro tenant no puede registrar movimientos en una sucursal ajena'
);

SELECT * FROM finish();

ROLLBACK;
