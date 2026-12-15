BEGIN;

SELECT plan(22);

INSERT INTO auth.users (id, email)
VALUES ('98200000-0000-0000-0000-000000000001', 'sale.inventory.owner@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES (982001, 'Sale Inventory Tenant', 'sale-inventory-tenant', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES ('98200000-0000-0000-0000-000000000001', 'Sale Inventory Owner', 'employee', true)
ON CONFLICT (id) DO UPDATE
SET full_name=EXCLUDED.full_name, role='employee', is_active=true;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 982001, '98200000-0000-0000-0000-000000000001'::uuid, r.id, true
FROM public.roles r
WHERE r.organization_id = 982001 AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES (982001, 982001, 'Sale Inventory Branch', 'sale-inventory-branch', true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES (982101, 982001, 'SALE-INV-001', 'Sale Inventory Test Product', true);

INSERT INTO public.price_history (supermarket_id, product_id, price, source)
VALUES (982001, 982101, 2.50, 'test');

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '98200000-0000-0000-0000-000000000001', true);

INSERT INTO public.inventory_movements (
    supermarket_id, product_id, movement_type, quantity_delta, reason
) VALUES (982001, 982101, 'entry', 12, 'Test opening stock');

UPDATE public.inventory
SET minimum_stock = 5
WHERE supermarket_id = 982001 AND product_id = 982101;

SELECT ok(
    NOT (
        SELECT p.prosecdef
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname='public'
          AND p.oid='public.pri_post_sale_with_inventory(bigint,text,timestamptz,text,jsonb)'::regprocedure
    ),
    'The exposed POS RPC is SECURITY INVOKER'
);
SELECT ok(
    (
        SELECT p.prosecdef
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname='private'
          AND p.oid='private.pri_post_sale_with_inventory(bigint,text,timestamptz,text,jsonb)'::regprocedure
    ),
    'The privileged POS implementation is isolated in the private schema'
);
SELECT ok(
    has_function_privilege(
        'authenticated',
        'public.pri_post_sale_with_inventory(bigint,text,timestamp with time zone,text,jsonb)',
        'EXECUTE'
    ),
    'Authenticated users can invoke the guarded sale posting RPC'
);
SELECT ok(
    NOT has_function_privilege(
        'anon',
        'public.pri_post_sale_with_inventory(bigint,text,timestamp with time zone,text,jsonb)',
        'EXECUTE'
    ),
    'Anonymous users cannot invoke the sale posting RPC'
);
SELECT ok(
    (SELECT relrowsecurity FROM pg_class WHERE oid='public.inventory_alerts'::regclass),
    'Inventory alerts have row-level security enabled'
);
SELECT ok(
    EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgrelid='public.inventory'::regclass
          AND tgname='inventory_threshold_alerts_after_write'
          AND NOT tgisinternal
    ),
    'Inventory balance writes synchronize threshold alerts'
);

SELECT is(
    public.pri_post_sale_with_inventory(
        982001, 'POS-982001-0001', now(), 'pos',
        '[{"product_id":982101,"quantity":8,"unit_price":2.50,"discount":0}]'::jsonb
    )->>'duplicate',
    'false',
    'A new ticket is posted once'
);

SELECT is(
    (SELECT stock_quantity FROM public.inventory
     WHERE supermarket_id=982001 AND product_id=982101),
    4::numeric,
    'A confirmed sale of eight reduces branch stock from twelve to four'
);

SELECT is(
    (SELECT count(*) FROM public.inventory_movements
     WHERE supermarket_id=982001 AND product_id=982101
       AND movement_type='sale' AND quantity_delta=-8
       AND idempotency_key = 'sale:' || (SELECT id::text FROM public.sales WHERE external_id='POS-982001-0001') || ':982101'
       AND csv_import_id IS NULL AND csv_source_row_number IS NULL),
    1::bigint,
    'The sale creates exactly one negative ledger movement'
);

SELECT is(
    (SELECT count(*) FROM public.sales
     WHERE supermarket_id=982001 AND external_id='POS-982001-0001'),
    1::bigint,
    'The ticket header is persisted once'
);

SELECT is(
    (SELECT alert_type FROM public.inventory_alerts
     WHERE supermarket_id=982001 AND product_id=982101 AND status='open'),
    'low_stock',
    'Crossing the configured minimum opens a low-stock alert'
);

-- A later catalog price must not invalidate an idempotent replay.
INSERT INTO public.price_history (supermarket_id, product_id, price, source)
VALUES (982001, 982101, 2.75, 'test-price-change');

SELECT is(
    public.pri_post_sale_with_inventory(
        982001, 'POS-982001-0001',
        (SELECT sold_at FROM public.sales WHERE external_id='POS-982001-0001'),
        'pos',
        '[{"product_id":982101,"quantity":8,"unit_price":2.50,"discount":0}]'::jsonb
    )->>'duplicate',
    'true',
    'An identical retry is recognized as a duplicate'
);

SELECT is(
    (SELECT stock_quantity FROM public.inventory
     WHERE supermarket_id=982001 AND product_id=982101),
    4::numeric,
    'An identical retry does not deduct stock a second time'
);

SELECT throws_ok(
    $$SELECT public.pri_post_sale_with_inventory(
        982001, 'POS-982001-0001', now(), 'pos',
        '[{"product_id":982101,"quantity":7,"unit_price":2.50,"discount":0}]'::jsonb
    )$$,
    '23505',
    'External ticket already exists with different contents',
    'Reusing a ticket key with different contents is rejected'
);

SELECT throws_ok(
    $$SELECT public.pri_post_sale_with_inventory(
        982001, 'POS-982001-0004', now(), 'pos',
        '[{"product_id":982101,"quantity":1,"unit_price":2.49,"discount":0}]'::jsonb
    )$$,
    '23514',
    'Sale price does not match the latest authorized branch price',
    'The RPC rejects a client-supplied price that differs from the branch price book'
);

SELECT is(
    (SELECT count(*) FROM public.sales
     WHERE supermarket_id=982001 AND external_id='POS-982001-0004'),
    0::bigint,
    'A rejected price leaves no sale header behind'
);

SELECT is(
    public.pri_post_sale_with_inventory(
        982001, 'POS-982001-0002', now(), 'pos',
        '[{"product_id":982101,"quantity":4,"unit_price":2.75,"discount":0}]'::jsonb
    )->>'duplicate',
    'false',
    'A second valid ticket can consume the remaining stock'
);

SELECT is(
    (SELECT stock_quantity FROM public.inventory
     WHERE supermarket_id=982001 AND product_id=982101),
    0::numeric,
    'The second sale brings stock exactly to zero'
);

SELECT is(
    (SELECT alert_type FROM public.inventory_alerts
     WHERE supermarket_id=982001 AND product_id=982101 AND status='open'),
    'out_of_stock',
    'Zero stock replaces the low-stock alert with an out-of-stock alert'
);

SELECT is(
    (SELECT count(*) FROM public.inventory_alerts
     WHERE supermarket_id=982001 AND product_id=982101
       AND alert_type='low_stock' AND status='resolved'),
    1::bigint,
    'The prior low-stock episode is retained as resolved history'
);

SELECT throws_ok(
    $$SELECT public.pri_post_sale_with_inventory(
        982001, 'POS-982001-0003', now(), 'pos',
        '[{"product_id":982101,"quantity":1,"unit_price":2.50,"discount":0}]'::jsonb
    )$$,
    '23514',
    NULL,
    'A sale that exceeds stock is rejected'
);

SELECT is(
    (SELECT count(*) FROM public.sales
     WHERE supermarket_id=982001 AND external_id='POS-982001-0003'),
    0::bigint,
    'A rejected sale leaves no sale header behind'
);

SELECT * FROM finish();
ROLLBACK;
