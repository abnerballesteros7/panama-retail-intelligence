BEGIN;

SELECT plan(12);

SELECT ok(
    has_function_privilege(
        'authenticated',
        'public.pri_import_product_with_provenance(bigint,bigint,integer,text,text,text,text,text,text)',
        'EXECUTE'
    ),
    'authenticated puede invocar el endpoint público de importación de productos'
);
SELECT ok(
    NOT has_function_privilege(
        'anon',
        'public.pri_import_product_with_provenance(bigint,bigint,integer,text,text,text,text,text,text)',
        'EXECUTE'
    ),
    'anon no puede invocar el endpoint público de productos'
);
SELECT throws_ok(
    $$SELECT public.pri_import_product_with_provenance(NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL)$$,
    '22023', NULL,
    'PostgREST resuelve el RPC público de productos y la validación privada rechaza datos inválidos'
);

SELECT ok(
    has_function_privilege(
        'authenticated',
        'public.pri_import_inventory_snapshot(bigint,bigint,bigint,numeric,numeric,integer)',
        'EXECUTE'
    ),
    'authenticated puede invocar el endpoint público de inventario'
);
SELECT ok(
    NOT has_function_privilege(
        'anon',
        'public.pri_import_inventory_snapshot(bigint,bigint,bigint,numeric,numeric,integer)',
        'EXECUTE'
    ),
    'anon no puede invocar el endpoint público de inventario'
);
SELECT throws_ok(
    $$SELECT public.pri_import_inventory_snapshot(NULL,NULL,NULL,NULL,NULL,NULL)$$,
    '22023', NULL,
    'PostgREST resuelve el RPC público de inventario y la validación privada rechaza datos inválidos'
);

SELECT ok(
    has_function_privilege(
        'authenticated',
        'public.pri_import_price_with_provenance(bigint,bigint,bigint,numeric,text,integer)',
        'EXECUTE'
    ),
    'authenticated puede invocar el endpoint público de precios'
);
SELECT ok(
    NOT has_function_privilege(
        'anon',
        'public.pri_import_price_with_provenance(bigint,bigint,bigint,numeric,text,integer)',
        'EXECUTE'
    ),
    'anon no puede invocar el endpoint público de precios'
);
SELECT throws_ok(
    $$SELECT public.pri_import_price_with_provenance(NULL,NULL,NULL,NULL,NULL,NULL)$$,
    '22023', NULL,
    'PostgREST resuelve el RPC público de precios y la validación privada rechaza datos inválidos'
);

SELECT ok(
    has_function_privilege(
        'authenticated',
        'public.pri_import_sale_with_provenance(bigint,bigint,text,timestamptz,text,jsonb)',
        'EXECUTE'
    ),
    'authenticated puede invocar el endpoint público de tickets POS'
);
SELECT ok(
    NOT has_function_privilege(
        'anon',
        'public.pri_import_sale_with_provenance(bigint,bigint,text,timestamptz,text,jsonb)',
        'EXECUTE'
    ),
    'anon no puede invocar el endpoint público de tickets POS'
);
SELECT throws_ok(
    $$SELECT public.pri_import_sale_with_provenance(NULL,NULL,NULL,NULL,NULL,NULL)$$,
    '22023', NULL,
    'PostgREST resuelve el RPC público de tickets y la validación privada rechaza datos inválidos'
);

SELECT * FROM finish();
ROLLBACK;
