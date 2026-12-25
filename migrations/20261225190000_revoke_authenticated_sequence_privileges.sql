-- Remove direct access to public sequences from client-facing roles.
-- Identity columns remain insertable through table privileges; callers do not
-- need direct USAGE/SELECT/UPDATE on the backing sequence.
BEGIN;

REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public
FROM PUBLIC, anon, authenticated;

-- Apply the same least-privilege rule to sequences created by future migrations.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated;

COMMIT;
