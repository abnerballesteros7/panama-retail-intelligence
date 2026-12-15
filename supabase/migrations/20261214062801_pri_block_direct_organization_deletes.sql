DROP POLICY IF EXISTS organizations_delete_super_admin ON public.organizations;
REVOKE DELETE ON TABLE public.organizations FROM authenticated;