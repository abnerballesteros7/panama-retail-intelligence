BEGIN;
SELECT plan(3);

SELECT ok(
  position('p.role = om.role' in pg_get_functiondef('private.has_org_permission(bigint,text)'::regprocedure)) = 0,
  'tenant permission checks do not equate global profile role with membership role'
);

SELECT ok(
  EXISTS (
    SELECT 1
    FROM pg_trigger t
    WHERE t.tgname = 'pri_guard_organization_billing_fields'
      AND t.tgrelid = 'public.organizations'::regclass
      AND NOT t.tgisinternal
  ),
  'subscription plan changes are guarded by a database trigger'
);

SELECT ok(
  position('NEW.subscription_plan' in pg_get_functiondef('private.pri_guard_organization_billing_fields()'::regprocedure)) > 0
  AND position('private.is_super_admin()' in pg_get_functiondef('private.pri_guard_organization_billing_fields()'::regprocedure)) > 0,
  'only platform Super Admin can change subscription_plan'
);

SELECT * FROM finish();
ROLLBACK;
