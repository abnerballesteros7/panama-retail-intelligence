-- Keep the organization-module SELECT policy singular while preserving
-- Super Admin management for all write operations.
DROP POLICY IF EXISTS organization_modules_manage_super_admin
  ON public.organization_modules;

CREATE POLICY organization_modules_insert_super_admin
  ON public.organization_modules
  FOR INSERT TO authenticated
  WITH CHECK (private.is_super_admin());

CREATE POLICY organization_modules_update_super_admin
  ON public.organization_modules
  FOR UPDATE TO authenticated
  USING (private.is_super_admin())
  WITH CHECK (private.is_super_admin());

CREATE POLICY organization_modules_delete_super_admin
  ON public.organization_modules
  FOR DELETE TO authenticated
  USING (private.is_super_admin());
