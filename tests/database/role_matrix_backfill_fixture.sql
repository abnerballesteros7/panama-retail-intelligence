-- Seed a pre-existing tenant with stale role grants before the role-matrix backfill migration runs.
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (963001,'PRI Existing Role Matrix','pri-existing-role-matrix',true,'free');

INSERT INTO public.role_permissions(role_id,permission_id)
SELECT r.id,p.id
FROM public.roles r
CROSS JOIN public.permissions p
WHERE r.organization_id=963001
  AND r.slug IN ('analyst','employee')
  AND p.permission_key IN ('products.update','sales.create','inventory.update')
ON CONFLICT DO NOTHING;
