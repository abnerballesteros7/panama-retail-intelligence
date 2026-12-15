BEGIN;

SELECT plan(12);

SELECT has_table('public', 'integration_connections', 'integration registry table exists');
SELECT ok(
  (SELECT relrowsecurity FROM pg_class WHERE oid='public.integration_connections'::regclass),
  'integration registry has row-level security enabled'
);
SELECT ok(
  has_table_privilege('authenticated','public.integration_connections','SELECT'),
  'authenticated can read through RLS'
);
SELECT ok(
  has_table_privilege('authenticated','public.integration_connections','INSERT'),
  'authenticated can submit requests through RLS'
);
SELECT ok(
  NOT has_table_privilege('authenticated','public.integration_connections','UPDATE'),
  'authenticated cannot directly change connection status'
);
SELECT ok(
  NOT has_table_privilege('anon','public.integration_connections','SELECT'),
  'anonymous cannot read integration metadata'
);
SELECT ok(
  EXISTS (SELECT 1 FROM public.permissions WHERE permission_key='integrations.manage')
  AND EXISTS (SELECT 1 FROM public.permissions WHERE permission_key='integrations.read'),
  'integration permissions are registered as feature add-ons'
);


SELECT ok(
  EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.slug='manager' AND p.permission_key='integrations.manage'
  ) AND EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.slug='manager' AND p.permission_key='integrations.read'
  ),
  'Manager receives integration read/manage feature grants'
);

SELECT ok(
  EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.slug='analyst' AND p.permission_key='integrations.read'
  ) AND NOT EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.slug='analyst' AND p.permission_key='integrations.manage'
  ),
  'Analyst receives read-only integration access'
);


SELECT ok(
  EXISTS (
    SELECT 1 FROM pg_trigger t
    JOIN pg_class c ON c.oid=t.tgrelid
    JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relname='roles'
      AND t.tgname='roles_default_integration_permissions'
      AND NOT t.tgisinternal
  ),
  'new tenant roles receive integration feature grants'
);


SELECT ok(
  EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.slug='owner' AND p.permission_key='integrations.manage'
  ) AND EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.slug='owner' AND p.permission_key='integrations.read'
  ),
  'Owner receives full integration registry permissions'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM public.roles r
    JOIN public.role_permissions rp ON rp.role_id=r.id
    JOIN public.permissions p ON p.id=rp.permission_id
    WHERE r.slug='employee' AND p.permission_key IN ('integrations.read','integrations.manage')
  ),
  'Employee receives no integration registry permissions by default'
);

SELECT * FROM finish();
ROLLBACK;
