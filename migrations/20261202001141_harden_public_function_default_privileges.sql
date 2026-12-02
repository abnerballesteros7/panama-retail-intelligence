-- Hosted Supabase migration execution runs as non-superuser postgres.
-- It may change defaults owned by postgres, but cannot alter supabase_admin ACLs.
-- Supabase-managed objects must be governed by provider-managed privileges.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA private
    REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated;
REVOKE ALL ON FUNCTION public.set_pri_ai_settings_updated_at()
    FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.sync_organization_member_role()
    FROM PUBLIC, anon, authenticated;