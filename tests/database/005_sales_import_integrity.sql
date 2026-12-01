BEGIN;

SELECT plan(25);

-- Fixtures: two tenants, a Manager and an Analyst assigned only to Branch A.
INSERT INTO auth.users (id)
VALUES
    ('95000000-0000-0000-0000-000000000001'),
    ('95000000-0000-0000-0000-000000000002');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (950001, 'PRI Sales Import Test', 'pri-sales-import-test', true, 'free'),
    (950002, 'PRI Sales Foreign Test', 'pri-sales-foreign-test', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('95000000-0000-0000-0000-000000000001', 'PRI Import Manager', 'manager', true),
    ('95000000-0000-0000-0000-000000000002', 'PRI Import Analyst', 'analyst', true);

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 950001, u.user_id, r.id, true
FROM (
    VALUES
        ('95000000-0000-0000-0000-000000000001'::uuid, 'manager'::text),
        ('95000000-0000-0000-0000-000000000002'::uuid, 'analyst'::text)
) AS u(user_id, role_slug)
JOIN public.roles r
  ON r.organization_id = 950001
 AND r.slug = u.role_slug;

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (950001, 950001, 'PRI Import Branch A', 'pri-import-branch-a', true),
    (950002, 950002, 'PRI Import Branch B', 'pri-import-branch-b', true);

INSERT INTO public.user_supermarket_access (user_id, supermarket_id, is_active)
VALUES
    ('95000000-0000-0000-0000-000000000001', 950001, true),
    ('95000000-0000-0000-0000-000000000002', 950001, true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES
    (950101, 950001, 'PRI-IMP-A-001', 'Producto importación A1', true),
    (950102, 950001, 'PRI-IMP-A-002', 'Producto importación A2', true),
    (950103, 950002, 'PRI-IMP-B-001', 'Producto importación B1', true);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '95000000-0000-0000-0000-000000000001',
    true
);

-- Core POS import: total, lines, source normalization and idempotency.
WITH result AS (
    SELECT public.pri_import_sale_with_items(
        950001,
        'POS-950001-0001',
        '2026-12-01T10:00:00Z'::timestamptz,
        '   ',
        '[
          {"product_id":950101,"quantity":2,"unit_price":3.50,"discount":1.00},
          {"product_id":950102,"quantity":1,"unit_price":4.00,"discount":0}
        ]'::jsonb
    ) AS payload
)
SELECT is((SELECT (payload->>'duplicate')::boolean FROM result), false,
    'La importación crea un ticket nuevo y no lo marca como duplicado');

WITH result AS (
    SELECT public.pri_import_sale_with_items(
        950001, 'POS-950001-0001', now(), 'csv',
        '[{"product_id":950101,"quantity":2,"unit_price":3.50,"discount":1.00},
          {"product_id":950102,"quantity":1,"unit_price":4.00,"discount":0}]'::jsonb
    ) AS payload
)
SELECT is((SELECT (payload->>'items_inserted')::integer FROM result), 2,
    'La importación registra las dos líneas del ticket');

SELECT is(
    (SELECT total_amount FROM public.sales WHERE external_id = 'POS-950001-0001'),
    10.00::numeric,
    'El total del ticket descuenta correctamente los descuentos de sus líneas'
);

SELECT is(
    (SELECT source FROM public.sales WHERE external_id = 'POS-950001-0001'),
    'csv',
    'La fuente vacía se normaliza al valor predeterminado csv'
);

SELECT is(
    (SELECT count(*) FROM public.sale_items si
      JOIN public.sales s ON s.id = si.sale_id
     WHERE s.external_id = 'POS-950001-0001'),
    2::bigint,
    'Las líneas quedan vinculadas al ticket creado'
);

SELECT is(
    (SELECT discount FROM public.sale_items si
      JOIN public.sales s ON s.id = si.sale_id
     WHERE s.external_id = 'POS-950001-0001'
     ORDER BY si.id
     LIMIT 1),
    1.00::numeric,
    'El descuento individual se conserva en la línea importada'
);

WITH result AS (
    SELECT public.pri_import_sale_with_items(
        950001, 'POS-950001-0001', now(), 'csv',
        '[{"product_id":950101,"quantity":2,"unit_price":3.50,"discount":1.00}]'::jsonb
    ) AS payload
)
SELECT is((SELECT (payload->>'duplicate')::boolean FROM result), true,
    'Reimportar el mismo identificador externo se detecta como duplicado');

SELECT is(
    (SELECT count(*) FROM public.sales WHERE external_id = 'POS-950001-0001'),
    1::bigint,
    'La idempotencia impide crear un segundo ticket con el mismo identificador'
);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950001, '   ', now(), 'csv',
        '[{"product_id":950101,"quantity":1,"unit_price":1}]'::jsonb
    )$$,
    '22023',
    'Invalid external ticket identifier',
    'La RPC rechaza identificadores externos vacíos'
);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950001, 'POS-EMPTY-ITEMS', now(), 'csv', '[]'::jsonb
    )$$,
    '22023',
    'A ticket requires at least one item',
    'La RPC rechaza tickets sin líneas'
);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950001, 'POS-INVALID-QTY', now(), 'csv',
        '[{"product_id":950101,"quantity":0,"unit_price":1}]'::jsonb
    )$$,
    '22023',
    'Invalid ticket item values',
    'La RPC rechaza cantidades no positivas'
);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950001, 'POS-EXCESS-DISCOUNT', now(), 'csv',
        '[{"product_id":950101,"quantity":1,"unit_price":1,"discount":1.01}]'::jsonb
    )$$,
    '22023',
    'Invalid ticket item values',
    'La RPC rechaza descuentos superiores al importe de la línea'
);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950001, 'POS-NEGATIVE-PRICE', now(), 'csv',
        '[{"product_id":950101,"quantity":1,"unit_price":-1}]'::jsonb
    )$$,
    '22023',
    'Invalid ticket item values',
    'La RPC rechaza precios unitarios negativos'
);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950001, 'POS-NULL-DATE', NULL, 'csv',
        '[{"product_id":950101,"quantity":1,"unit_price":1}]'::jsonb
    )$$,
    '22023',
    'A ticket requires a timestamp and an items array',
    'La RPC exige fecha y hora para cada ticket'
);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950001, 'POS-FOREIGN-PRODUCT', now(), 'csv',
        '[{"product_id":950103,"quantity":1,"unit_price":1}]'::jsonb
    )$$,
    '23503',
    'One or more products do not belong to this branch',
    'La RPC rechaza productos pertenecientes a otra organización'
);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950002, 'POS-FOREIGN-BRANCH', now(), 'csv',
        '[{"product_id":950103,"quantity":1,"unit_price":1}]'::jsonb
    )$$,
    '42501',
    'Not authorized to import sales for this branch',
    'El Manager no puede importar tickets en una sucursal ajena'
);

-- Daily aggregates use the same branch permission and tenant integrity rules.
SELECT lives_ok(
    $$INSERT INTO public.daily_sales
        (supermarket_id, product_id, sale_date, quantity_sold, total_amount, source)
      VALUES (950001, 950101, '2026-12-01', 3, 10.50, 'csv')$$,
    'Manager puede registrar ventas diarias en su sucursal'
);

SELECT lives_ok(
    $$UPDATE public.daily_sales
         SET quantity_sold = 4, total_amount = 14.00
       WHERE supermarket_id = 950001
         AND product_id = 950101
         AND sale_date = '2026-12-01'$$,
    'Manager puede actualizar agregados diarios autorizados'
);

SELECT is(
    (SELECT quantity_sold FROM public.daily_sales
      WHERE supermarket_id = 950001
        AND product_id = 950101
        AND sale_date = '2026-12-01'),
    4::numeric,
    'El agregado diario conserva la cantidad actualizada'
);

SELECT throws_ok(
    $$INSERT INTO public.daily_sales
        (supermarket_id, product_id, sale_date, quantity_sold, total_amount)
      VALUES (950001, 950101, '2026-12-01', 1, 1)$$,
    '23505',
    NULL,
    'No se permiten dos agregados para el mismo producto, sucursal y fecha'
);

SELECT throws_ok(
    $$INSERT INTO public.daily_sales
        (supermarket_id, product_id, sale_date, quantity_sold, total_amount)
      VALUES (950001, 950101, '2026-12-02', -1, 1)$$,
    '23514',
    NULL,
    'La tabla rechaza cantidades diarias negativas'
);

SELECT throws_ok(
    $$INSERT INTO public.daily_sales
        (supermarket_id, product_id, sale_date, quantity_sold, total_amount)
      VALUES (950001, 950103, '2026-12-03', 1, 1)$$,
    'P0001',
    'El producto no pertenece a este supermercado',
    'El trigger rechaza ventas diarias con producto de otra sucursal'
);

-- Analyst has report/read access but cannot invoke the sales import workflow.
SELECT set_config(
    'request.jwt.claim.sub',
    '95000000-0000-0000-0000-000000000002',
    true
);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950001, 'POS-ANALYST', now(), 'csv',
        '[{"product_id":950101,"quantity":1,"unit_price":1}]'::jsonb
    )$$,
    '42501',
    'Not authorized to import sales for this branch',
    'Analyst no puede importar tickets sin sales.create'
);

-- A valid SQL role without an authenticated user must not use the RPC.
SELECT set_config('request.jwt.claim.sub', '', true);

SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_items(
        950001, 'POS-ANONYMOUS', now(), 'csv',
        '[{"product_id":950101,"quantity":1,"unit_price":1}]'::jsonb
    )$$,
    '42501',
    'Authentication required',
    'La RPC exige una identidad autenticada'
);

SELECT * FROM finish();

ROLLBACK;
