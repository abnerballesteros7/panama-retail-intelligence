-- Remove direct sequence privileges from authenticated API clients.
-- Identity columns continue to generate values through table INSERT privileges;
-- callers do not need direct USAGE/SELECT/UPDATE on their backing sequences.

REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM authenticated;

-- Prevent future public sequences created by postgres from inheriting direct
-- sequence privileges for authenticated API clients.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE ALL ON SEQUENCES FROM authenticated;
