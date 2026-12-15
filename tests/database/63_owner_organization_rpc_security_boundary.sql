BEGIN;

SELECT plan(4);

SELECT ok(
  NOT (
    SELECT p.prosecdef
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.oid = 'public.create_owner_organization(text,text,text)'::regprocedure
  ),
  'public owner organization RPC is SECURITY INVOKER'
);

SELECT ok(
  (
    SELECT p.prosecdef
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'private'
      AND p.oid = 'private.create_owner_organization(text,text,text)'::regprocedure
  ),
  'privileged implementation is isolated in private schema'
);

SELECT ok(
  has_function_privilege('authenticated', 'public.create_owner_organization(text,text,text)', 'EXECUTE'),
  'authenticated can execute the public adapter'
);

SELECT ok(
  NOT has_function_privilege('anon', 'public.create_owner_organization(text,text,text)', 'EXECUTE'),
  'anonymous cannot execute the public adapter'
);

SELECT * FROM finish();
ROLLBACK;
