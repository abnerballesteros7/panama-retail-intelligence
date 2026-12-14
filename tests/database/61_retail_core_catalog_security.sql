BEGIN;

SELECT plan(13);

SELECT ok(to_regclass('public.retail_products') IS NOT NULL,
    'Organization-level canonical catalog table exists');
SELECT ok(to_regclass('public.retail_product_identifiers') IS NOT NULL,
    'Canonical product identifiers table exists');
SELECT ok(to_regclass('public.branch_product_settings') IS NOT NULL,
    'Branch assortment and legacy crosswalk table exists');

SELECT ok((SELECT relrowsecurity FROM pg_class WHERE oid='public.retail_products'::regclass),
    'RLS is enabled on canonical products');
SELECT ok((SELECT relrowsecurity FROM pg_class WHERE oid='public.retail_product_identifiers'::regclass),
    'RLS is enabled on product identifiers');
SELECT ok((SELECT relrowsecurity FROM pg_class WHERE oid='public.branch_product_settings'::regclass),
    'RLS is enabled on branch product settings');

SELECT ok(EXISTS (
    SELECT 1 FROM pg_policy WHERE polrelid='public.retail_products'::regclass
      AND polname='retail_products_select_authorized'
), 'Canonical product reads require an organization permission policy');
SELECT ok(EXISTS (
    SELECT 1 FROM pg_policy WHERE polrelid='public.branch_product_settings'::regclass
      AND polname='branch_product_settings_select_authorized'
), 'Branch assortment reads require branch-scoped authorization');

SELECT ok(EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid='public.branch_product_settings'::regclass
      AND contype='f'
      AND pg_get_constraintdef(oid) LIKE '%Supermarkets%'
), 'Branch settings enforce a branch foreign key');
SELECT ok(EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid='public.branch_product_settings'::regclass
      AND contype='f'
      AND pg_get_constraintdef(oid) LIKE '%products%'
), 'Legacy product crosswalk preserves product foreign-key integrity');

SELECT ok(EXISTS (
    SELECT 1 FROM pg_indexes
    WHERE schemaname='public' AND indexname='retail_product_identifiers_organization_id_identifier_type_normalized_value_key'
), 'Identifiers are unique within organization and identifier type');

SELECT ok(position('profile.role' in pg_get_functiondef('private.has_org_permission(bigint,text)'::regprocedure)) = 0,
    'Organization permissions do not depend on the global profile role');
SELECT ok(position('user_supermarket_access' in pg_get_functiondef('private.has_retail_branch_permission(bigint,text)'::regprocedure)) > 0,
    'Non-Owner branch access is checked against explicit branch grants');

SELECT * FROM finish();
ROLLBACK;
