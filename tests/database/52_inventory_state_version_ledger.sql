BEGIN;

SELECT plan(11);

INSERT INTO auth.users (id, email)
VALUES ('98100000-0000-0000-0000-000000000001', 'inventory-version.owner@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES (981001, 'Inventory Version Tenant', 'inventory-version-tenant', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES ('98100000-0000-0000-0000-000000000001', 'Inventory Version Owner', 'owner', true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 981001, '98100000-0000-0000-0000-000000000001'::uuid, r.id, true
FROM public.roles r WHERE r.organization_id = 981001 AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES (981001, 981001, 'Inventory Version Branch', 'inventory-version-branch', true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES (981101, 981001, 'INV-VERSION-001', 'Inventory Version Product', true);

SELECT is(
    COALESCE((SELECT version FROM private.pri_inventory_state_versions
              WHERE supermarket_id = 981001 AND product_id = 981101), 0::bigint),
    0::bigint,
    'Una identidad de inventario nueva comienza sin versión'
);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '98100000-0000-0000-0000-000000000001',
    true
);

INSERT INTO public.inventory (supermarket_id, product_id, stock_quantity, minimum_stock)
VALUES (981001, 981101, 4, 0);

RESET ROLE;

SELECT is(
    (SELECT version FROM private.pri_inventory_state_versions
      WHERE supermarket_id = 981001 AND product_id = 981101),
    1::bigint,
    'INSERT crea una versión persistente'
);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '98100000-0000-0000-0000-000000000001',
    true
);
UPDATE public.inventory SET stock_quantity = 7
 WHERE supermarket_id = 981001 AND product_id = 981101;
RESET ROLE;

SELECT is(
    (SELECT version FROM private.pri_inventory_state_versions
      WHERE supermarket_id = 981001 AND product_id = 981101),
    2::bigint,
    'Un cambio de stock incrementa la versión'
);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '98100000-0000-0000-0000-000000000001',
    true
);
UPDATE public.inventory SET minimum_stock = 2
 WHERE supermarket_id = 981001 AND product_id = 981101;
RESET ROLE;

SELECT is(
    (SELECT version FROM private.pri_inventory_state_versions
      WHERE supermarket_id = 981001 AND product_id = 981101),
    3::bigint,
    'Un cambio exclusivo de minimum_stock incrementa la versión'
);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '98100000-0000-0000-0000-000000000001',
    true
);
UPDATE public.inventory SET minimum_stock = minimum_stock
 WHERE supermarket_id = 981001 AND product_id = 981101;
RESET ROLE;

SELECT is(
    (SELECT version FROM private.pri_inventory_state_versions
      WHERE supermarket_id = 981001 AND product_id = 981101),
    3::bigint,
    'Un UPDATE sin cambio real no incrementa la versión'
);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '98100000-0000-0000-0000-000000000001',
    true
);
DELETE FROM public.inventory
 WHERE supermarket_id = 981001 AND product_id = 981101;
RESET ROLE;

SELECT is(
    (SELECT version FROM private.pri_inventory_state_versions
      WHERE supermarket_id = 981001 AND product_id = 981101),
    4::bigint,
    'DELETE incrementa la versión sin borrar el historial'
);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '98100000-0000-0000-0000-000000000001',
    true
);
INSERT INTO public.inventory (supermarket_id, product_id, stock_quantity, minimum_stock)
VALUES (981001, 981101, 0, 0);
RESET ROLE;

SELECT is(
    (SELECT version FROM private.pri_inventory_state_versions
      WHERE supermarket_id = 981001 AND product_id = 981101),
    5::bigint,
    'Recrear la fila continúa la versión anterior, no reinicia a cero'
);

SET LOCAL ROLE service_role;
SELECT throws_ok(
    $$TRUNCATE TABLE public.inventory$$,
    '42501',
    'permission denied for table inventory',
    'service_role no tiene privilegio TRUNCATE sobre inventory'
);
-- The provenance FK rejects TRUNCATE before table triggers can run.
SELECT throws_ok(
    $$TRUNCATE TABLE public.inventory_movements$$,
    '42501',
    'permission denied for table inventory_movements',
    'service_role no tiene privilegio TRUNCATE sobre inventory_movements'
);

RESET ROLE;
SELECT throws_ok(
    $$TRUNCATE TABLE public.inventory$$,
    '42501',
    'TRUNCATE is disabled for inventory integrity',
    'El trigger también bloquea TRUNCATE inventory aunque lo ejecute el propietario'
);
SELECT throws_ok(
    $$TRUNCATE TABLE public.inventory_movements$$,
    '0A000',
    'cannot truncate a table referenced in a foreign key constraint',
    'La FK de procedencia impide TRUNCATE inventory_movements cuando existen filas vinculadas'
);
SELECT * FROM finish();
ROLLBACK;
