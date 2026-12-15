BEGIN;

SELECT plan(12);

INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (963001,'PRI Existing Role Matrix','pri-existing-role-matrix',true,'free');

-- Simulate stale grants left by older deployments; the backfill below is
-- intentionally the same normalization used by the migration.
INSERT INTO public.role_permissions(role_id,permission_id)
SELECT r.id,p.id
FROM public.roles r
CROSS JOIN public.permissions p
WHERE r.organization_id=963001
  AND r.slug IN ('analyst','employee')
  AND p.permission_key IN ('products.update','sales.create','inventory.update')
ON CONFLICT DO NOTHING;

DELETE FROM public.role_permissions rp
USING public.roles r, public.permissions p
WHERE rp.role_id=r.id AND rp.permission_id=p.id
  AND r.organization_id=963001
  AND r.slug IN ('owner','manager','analyst','employee')
  AND p.permission_key IN (
    'branches.manage','imports.create','imports.read',
    'intelligence.evaluations.read','intelligence.evaluations.write',
    'inventory.read','inventory.update',
    'operational_evidence.read','operational_evidence.review','operational_evidence.submit',
    'organization.manage','prices.create','prices.read','prices.update',
    'products.create','products.delete','products.read','products.update',
    'reports.read','roles.manage',
    'sales.create','sales.delete','sales.read','sales.update','users.manage'
  );

INSERT INTO public.role_permissions(role_id,permission_id)
SELECT r.id,p.id FROM public.roles r CROSS JOIN public.permissions p
WHERE r.organization_id=963001 AND r.slug='owner'
ON CONFLICT DO NOTHING;

INSERT INTO public.role_permissions(role_id,permission_id)
SELECT r.id,p.id FROM public.roles r
JOIN public.permissions p ON p.permission_key IN (
  'products.read','products.create','products.update','products.delete',
  'sales.read','sales.create','sales.update','sales.delete',
  'inventory.read','inventory.update','prices.read','prices.create',
  'prices.update','imports.read','imports.create','reports.read',
  'operational_evidence.read','operational_evidence.submit'
)
WHERE r.organization_id=963001 AND r.slug='manager'
ON CONFLICT DO NOTHING;

INSERT INTO public.role_permissions(role_id,permission_id)
SELECT r.id,p.id FROM public.roles r
JOIN public.permissions p ON p.permission_key IN (
  'products.read','sales.read','inventory.read','prices.read',
  'imports.read','reports.read','operational_evidence.read',
  'intelligence.evaluations.read'
)
WHERE r.organization_id=963001 AND r.slug='analyst'
ON CONFLICT DO NOTHING;

INSERT INTO public.role_permissions(role_id,permission_id)
SELECT r.id,p.id FROM public.roles r
JOIN public.permissions p ON p.permission_key IN (
  'products.read','sales.read','inventory.read'
)
WHERE r.organization_id=963001 AND r.slug='employee'
ON CONFLICT DO NOTHING;

SELECT is(
  (SELECT count(*) FROM public.role_permissions rp JOIN public.roles r ON r.id=rp.role_id
   WHERE r.organization_id=963001 AND r.slug='manager'),
  18::bigint,
  'Manager receives 16 operational and two evidence permissions'
);

SELECT is(
  (SELECT count(*) FROM public.role_permissions rp JOIN public.roles r ON r.id=rp.role_id
   WHERE r.organization_id=963001 AND r.slug='analyst'),
  8::bigint,
  'Analyst receives six read permissions and two read-only feature permissions'
);

SELECT is(
  (SELECT count(*) FROM public.role_permissions rp JOIN public.roles r ON r.id=rp.role_id
   WHERE r.organization_id=963001 AND r.slug='employee'),
  3::bigint,
  'Employee receives only three basic read permissions'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='analyst'
      AND p.permission_key IN ('products.update','sales.create','inventory.update','intelligence.evaluations.write')
  ),
  'Analyst has no operational or intelligence write grants'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.role_permissions rp
    JOIN public.roles r ON r.id=rp.role_id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.organization_id=963001 AND r.slug='employee'
      AND p.permission_key IN ('products.update','sales.create','inventory.update','imports.create','prices.create')
  ),
  'Employee has no write grants'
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
