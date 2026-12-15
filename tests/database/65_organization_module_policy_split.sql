BEGIN;

SELECT plan(5);

SELECT is(
  (SELECT count(*)::integer FROM pg_policies
   WHERE schemaname='public' AND tablename='organization_modules'
     AND cmd='SELECT' AND permissive='PERMISSIVE'
     AND roles @> ARRAY['authenticated']::name[]),
  1,
  'organization_modules has one permissive authenticated SELECT policy'
);

SELECT ok(
  EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public'
    AND tablename='organization_modules'
    AND policyname='organization_modules_insert_super_admin'
    AND cmd='INSERT' AND with_check LIKE '%is_super_admin%'),
  'Super Admin INSERT is explicitly authorized'
);

SELECT ok(
  EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public'
    AND tablename='organization_modules'
    AND policyname='organization_modules_update_super_admin'
    AND cmd='UPDATE' AND qual LIKE '%is_super_admin%'
    AND with_check LIKE '%is_super_admin%'),
  'Super Admin UPDATE checks both old and new row'
);

SELECT ok(
  EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public'
    AND tablename='organization_modules'
    AND policyname='organization_modules_delete_super_admin'
    AND cmd='DELETE' AND qual LIKE '%is_super_admin%'),
  'Super Admin DELETE is explicitly authorized'
);

SELECT ok(
  EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public'
    AND tablename='organization_modules'
    AND policyname='organization_modules_select_member'
    AND cmd='SELECT'),
  'Member and Super Admin SELECT remains governed by the scoped read policy'
);

SELECT * FROM finish();
ROLLBACK;
