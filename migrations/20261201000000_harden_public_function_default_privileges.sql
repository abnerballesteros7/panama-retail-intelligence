-- Harden future function privileges in the public and private application schemas.
-- Existing RPCs keep their explicit grants; this changes defaults for functions
-- created by postgres or supabase_admin after this migration.

ALTER DEFAULT PRIVILEGES FOR ROLE postgres
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA private
    REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated;

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public
    REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA private
    REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated;

-- Trigger functions are invoked by PostgreSQL as part of their table/event
-- triggers; application roles do not need direct EXECUTE privileges.
REVOKE ALL ON FUNCTION public.set_pri_ai_settings_updated_at()
    FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.sync_organization_member_role()
    FROM PUBLIC, anon, authenticated;
