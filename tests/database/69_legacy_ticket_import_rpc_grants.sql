BEGIN;

SELECT plan(3);

SELECT ok(
  has_function_privilege(
    'authenticated',
    'public.pri_import_sale_with_items(bigint,text,timestamp with time zone,text,jsonb)',
    'EXECUTE'
  ),
  'Authenticated compatibility clients retain the legacy ticket RPC'
);

SELECT ok(
  NOT has_function_privilege(
    'anon',
    'public.pri_import_sale_with_items(bigint,text,timestamp with time zone,text,jsonb)',
    'EXECUTE'
  ),
  'Anonymous clients cannot invoke the legacy ticket RPC'
);

SELECT ok(
  has_function_privilege(
    'authenticated',
    'public.pri_import_sale_with_provenance(bigint,bigint,text,timestamp with time zone,text,jsonb)',
    'EXECUTE'
  )
  AND NOT has_function_privilege(
    'anon',
    'public.pri_import_sale_with_provenance(bigint,bigint,text,timestamp with time zone,text,jsonb)',
    'EXECUTE'
  ),
  'The provenance-aware ticket import RPC remains authenticated-only'
);

SELECT * FROM finish();
ROLLBACK;
