BEGIN;

SELECT plan(12);

SELECT is(
  (SELECT count(*) FROM public.role_permissions rp JOIN public.roles r ON r.id=rp.role_id
   WHERE r.organization_id=963001 AND r.slug='manager'),
  18::bigint,
  'Backfill gives existing Manager 18 operational and evidence permissions'
);
SELECT is(
  (SELECT count(*) FROM public.role_permissions rp JOIN public.roles r ON r.id=rp.role_id
   WHERE r.organization_id=963001 AND r.slug='analyst'),
  8::bigint,
  'Backfill gives existing Analyst eight read permissions'
);
SELECT is(
  (SELECT count(*) FROM public.role_permissions rp JOIN public.roles r ON r.id=rp.role_id
   WHERE r.organization_id=963001 AND r.slug='employee'),
  3::bigint,
  'Backfill gives existing Employee three basic read permissions'
);
SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='analyst'
      AND p.permission_key IN ('products.update','sales.create','inventory.update','intelligence.evaluations.write')
  ),
  'Backfill removes stale Analyst write grants'
);
SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='employee'
      AND p.permission_key IN ('products.update','sales.create','inventory.update','imports.create','prices.create')
  ),
  'Backfill removes stale Employee write grants'
);
SELECT ok(
  EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='analyst'
      AND p.permission_key='intelligence.evaluations.read'
  ),
  'Analyst can read intelligence evaluations'
);
SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='analyst'
      AND p.permission_key='intelligence.evaluations.write'
  ),
  'Analyst cannot write intelligence evaluations'
);
SELECT ok(
  EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='manager'
      AND p.permission_key='operational_evidence.submit'
  ),
  'Manager can submit operational evidence'
);
SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='manager'
      AND p.permission_key='operational_evidence.review'
  ),
  'Manager cannot review operational evidence'
);
SELECT ok(
  EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='owner'
      AND p.permission_key='users.manage'
  ),
  'Owner retains organization user administration'
);
SELECT ok(
  EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='owner'
      AND p.permission_key='organization.manage'
  ),
  'Owner receives organization management'
);
SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='employee'
      AND p.permission_key='users.manage'
  ),
  'Employee cannot administer organization users'
);

SELECT * FROM finish();
ROLLBACK;
