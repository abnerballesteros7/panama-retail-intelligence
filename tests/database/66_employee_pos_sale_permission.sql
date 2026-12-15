BEGIN;

SELECT plan(6);

INSERT INTO public.organizations (id,name,slug,is_active,subscription_plan)
VALUES (985001,'Employee POS Permission Tenant','employee-pos-permission-tenant',true,'free');

SELECT ok(
  EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=985001 AND r.slug='employee' AND p.permission_key='sales.create'
  ) AND EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=985001 AND r.slug='employee' AND p.permission_key='inventory.sale_post'
  ),
  'Employee can post a POS sale through the atomic inventory writer'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=985001 AND r.slug='employee'
      AND p.permission_key IN ('inventory.update','products.create','prices.create','imports.create')
  ),
  'Employee cannot manually adjust stock, create products, change prices or import data'
);

SELECT ok(
  EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=985001 AND r.slug='manager' AND p.permission_key='inventory.sale_post'
  ),
  'Manager receives the atomic POS sale capability'
);

SELECT ok(
  EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=985001 AND r.slug='owner' AND p.permission_key='inventory.sale_post'
  ),
  'Owner receives the atomic POS sale capability'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=985001 AND r.slug='analyst'
      AND p.permission_key IN ('sales.create','inventory.sale_post')
  ),
  'Analyst remains read-only for POS and inventory'
);

SELECT ok(
  EXISTS (
    SELECT 1 FROM pg_trigger t
    WHERE t.tgrelid='public.roles'::regclass
      AND t.tgname='roles_default_pos_sale_permissions'
      AND NOT t.tgisinternal
  ),
  'Future tenant roles receive the same POS feature grants'
);

SELECT * FROM finish();
ROLLBACK;
