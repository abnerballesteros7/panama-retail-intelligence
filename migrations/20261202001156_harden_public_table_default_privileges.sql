-- Supabase hosted execution cannot alter supabase_admin-owned defaults.
-- Apply least-privilege defaults to objects created by the migration role postgres.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres
    REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA private
    REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated;