BEGIN;

SELECT plan(16);

SELECT has_table('public','foodtrace_item_products','FoodTrace to Retail Core mapping table exists');
SELECT ok(
  (SELECT relrowsecurity FROM pg_class WHERE oid='public.foodtrace_item_products'::regclass),
  'mapping table has RLS enabled'
);
SELECT ok(
  has_table_privilege('authenticated','public.foodtrace_item_products','SELECT')
  AND has_table_privilege('authenticated','public.foodtrace_item_products','INSERT'),
  'authenticated users have only RLS-gated read and insert grants'
);
SELECT ok(
  NOT has_table_privilege('authenticated','public.foodtrace_item_products','UPDATE')
  AND NOT has_table_privilege('authenticated','public.foodtrace_item_products','DELETE'),
  'mapping records cannot be rewritten or deleted by clients'
);
SELECT ok(
  NOT has_table_privilege('anon','public.foodtrace_item_products','SELECT'),
  'anonymous users cannot read mappings'
);
SELECT ok(
  EXISTS (
    SELECT 1 FROM pg_trigger t
    WHERE t.tgrelid='public.foodtrace_item_products'::regclass
      AND t.tgname='foodtrace_validate_retail_product_link'
      AND NOT t.tgisinternal
  ),
  'link trigger validates Retail Core unit and product state'
);
SELECT ok(
  EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.foodtrace_item_products'::regclass AND conname='foodtrace_item_products_item_branch_key'),
  'each FoodTrace item has at most one Retail Core mapping per branch'
);
SELECT ok(
  EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.foodtrace_item_products'::regclass AND conname='foodtrace_item_products_product_branch_key'),
  'a Retail Core product cannot be duplicated across FoodTrace items in one branch'
);

SELECT ok(
  NOT (
    SELECT p.prosecdef FROM pg_proc p
    JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='public'
      AND p.oid='public.foodtrace_link_retail_product(bigint,bigint,text)'::regprocedure
  ),
  'public product linker is SECURITY INVOKER'
);
SELECT ok(
  (
    SELECT p.prosecdef FROM pg_proc p
    JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='private'
      AND p.oid='private.foodtrace_link_retail_product(bigint,bigint,text)'::regprocedure
  ),
  'privileged product linker is isolated in private schema'
);
SELECT ok(
  has_function_privilege('authenticated','public.foodtrace_link_retail_product(bigint,bigint,text)','EXECUTE')
  AND NOT has_function_privilege('anon','public.foodtrace_link_retail_product(bigint,bigint,text)','EXECUTE'),
  'only authenticated users can invoke the guarded linker'
);


INSERT INTO auth.users (id, email)
VALUES ('98400000-0000-0000-0000-000000000001', 'foodtrace.link.owner@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES (984001, 'FoodTrace Link Tenant', 'foodtrace-link-tenant', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES ('98400000-0000-0000-0000-000000000001', 'FoodTrace Link Owner', 'employee', true)
ON CONFLICT (id) DO UPDATE
SET full_name=EXCLUDED.full_name, role='employee', is_active=true;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 984001, '98400000-0000-0000-0000-000000000001'::uuid, r.id, true
FROM public.roles r
WHERE r.organization_id=984001 AND r.slug='owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES (984001,984001,'FoodTrace Link Branch','foodtrace-link-branch',true);

INSERT INTO public.products (id, supermarket_id, sku, name, unit, is_active)
VALUES (984101,984001,'FT-CORE-001','Leche entera','L',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','98400000-0000-0000-0000-000000000001',true);

SELECT ok(
  public.foodtrace_link_retail_product(984001,984101,'raw_material') > 0,
  'links an existing Retail Core product by creating only its FoodTrace classification'
);
SELECT is(
  public.foodtrace_link_retail_product(984001,984101,'raw_material'),
  (SELECT id FROM public.foodtrace_items WHERE organization_id=984001 AND item_code='FT-CORE-001'),
  'repeating the same link returns the same FoodTrace classification'
);
SELECT is(
  (SELECT count(*) FROM public.foodtrace_item_products WHERE branch_id=984001 AND product_id=984101),
  1::bigint,
  'retries do not create duplicate mappings'
);
SELECT is(
  (SELECT count(*) FROM public.foodtrace_items WHERE organization_id=984001 AND item_code='FT-CORE-001'),
  1::bigint,
  'retries do not create duplicate traceability classifications'
);
SELECT is(
  (SELECT count(*) FROM public.products WHERE supermarket_id=984001 AND sku='FT-CORE-001'),
  1::bigint,
  'linking never creates a duplicate commercial product'
);

SELECT * FROM finish();
ROLLBACK;
