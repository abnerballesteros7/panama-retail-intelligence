BEGIN;

SELECT plan(11);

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

SELECT * FROM finish();
ROLLBACK;
