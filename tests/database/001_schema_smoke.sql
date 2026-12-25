BEGIN;

SELECT plan(29);

SELECT is(
  (SELECT count(*)::int FROM pg_tables WHERE schemaname = 'public'),
  44,
  'PRI contiene las 44 tablas del esquema restaurado'
);

SELECT is(
  (SELECT count(*)::int FROM pg_policies WHERE schemaname = 'public'),
  113,
  'PRI conserva las 113 politicas RLS del esquema restaurado'
);

SELECT is(
  (SELECT count(*)::int FROM pg_trigger WHERE NOT tgisinternal),
  39,
  'PRI conserva los 39 triggers del esquema restaurado'
);

SELECT is(
  (SELECT count(*)::int FROM pg_constraint c
   JOIN pg_namespace n ON n.oid = c.connamespace
   WHERE n.nspname = 'public' AND c.contype <> 'n'),
  305,
  'PRI conserva las 305 restricciones públicas distintas de NOT NULL'
);

SELECT is(
  (SELECT count(*)::int
   FROM pg_attribute a
   JOIN pg_class c ON c.oid = a.attrelid
   JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname IN ('public','auth')
     AND c.relkind IN ('r','p')
     AND a.attnum > 0
     AND NOT a.attisdropped
     AND a.attnotnull),
  327,
  'PRI conserva las 327 columnas NOT NULL'
);

SELECT is(
  (SELECT count(*)::int FROM pg_class
   WHERE relkind = 'r'
     AND relnamespace = 'public'::regnamespace
     AND relrowsecurity),
  44,
  'Las 44 tablas tienen RLS habilitado'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1 FROM pg_tables t
    WHERE t.schemaname = 'public'
      AND NOT EXISTS (
        SELECT 1 FROM pg_class c
        WHERE c.relname = t.tablename
          AND c.relnamespace = 'public'::regnamespace
          AND c.relrowsecurity
      )
  ),
  'No existen tablas publicas sin RLS'
);

SELECT ok(to_regprocedure('auth.uid()') IS NOT NULL,
  'Existe auth.uid()');

SELECT ok(to_regprocedure('private.is_super_admin()') IS NOT NULL,
  'Existe private.is_super_admin()');

SELECT ok(to_regprocedure('private.can_access_supermarket(bigint)') IS NOT NULL,
  'Existe private.can_access_supermarket(bigint)');

SELECT ok(to_regprocedure('private.can_manage_org(bigint)') IS NOT NULL,
  'Existe private.can_manage_org(bigint)');

SELECT ok(to_regprocedure('private.has_permission(bigint,text)') IS NOT NULL,
  'Existe private.has_permission(bigint,text)');

SELECT ok(to_regprocedure('private.has_org_permission(bigint,text)') IS NOT NULL,
  'Existe private.has_org_permission(bigint,text)');

SELECT ok(to_regprocedure('private.current_user_role()') IS NOT NULL,
  'Existe private.current_user_role()');

SELECT ok(
  (SELECT prosecdef FROM pg_proc
   WHERE oid = 'private.can_manage_org(bigint)'::regprocedure),
  'can_manage_org utiliza SECURITY DEFINER'
);

SELECT ok(
  (SELECT prosecdef FROM pg_proc
   WHERE oid = 'private.is_super_admin()'::regprocedure),
  'is_super_admin utiliza SECURITY DEFINER'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE p.prosecdef
      AND n.nspname IN ('public', 'private')
      AND NOT EXISTS (
        SELECT 1
        FROM unnest(COALESCE(p.proconfig, ARRAY[]::text[])) AS setting
        WHERE setting LIKE 'search_path=%'
      )
  ),
  'Todas las funciones SECURITY DEFINER fijan un search_path explícito'
);

SELECT ok(
  (SELECT NOT rolbypassrls FROM pg_roles WHERE rolname = 'anon')
  AND (SELECT NOT rolbypassrls FROM pg_roles WHERE rolname = 'authenticated')
  AND (SELECT rolbypassrls FROM pg_roles WHERE rolname = 'service_role'),
  'Los roles anon/authenticated ejercitan RLS y service_role conserva BYPASSRLS'
);

SELECT ok(
  NOT has_function_privilege(
    'anon', 'public.claim_user_access_request(bigint)', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated', 'public.claim_user_access_request(bigint)', 'EXECUTE'
  )
  AND has_function_privilege(
    'service_role', 'public.claim_user_access_request(bigint)', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'anon', 'public.reopen_user_access_request_if_no_auth_user(bigint)', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated', 'public.reopen_user_access_request_if_no_auth_user(bigint)', 'EXECUTE'
  )
  AND has_function_privilege(
    'service_role', 'public.reopen_user_access_request_if_no_auth_user(bigint)', 'EXECUTE'
  ),
  'Solo service_role puede reservar y recuperar solicitudes de acceso'
);

SELECT ok(
  NOT has_function_privilege(
    'anon', 'public.set_pri_ai_settings_updated_at()', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated', 'public.set_pri_ai_settings_updated_at()', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'anon', 'public.sync_organization_member_role()', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated', 'public.sync_organization_member_role()', 'EXECUTE'
  ),
  'Los roles de aplicación no ejecutan directamente funciones reservadas a triggers'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1
    FROM pg_default_acl d
    LEFT JOIN pg_namespace n ON n.oid = d.defaclnamespace
    JOIN pg_roles owner_role ON owner_role.oid = d.defaclrole
    CROSS JOIN LATERAL aclexplode(d.defaclacl) acl
    LEFT JOIN pg_roles grantee_role ON grantee_role.oid = acl.grantee
    WHERE d.defaclobjtype = 'f'
      AND owner_role.rolname = 'postgres'
      AND (d.defaclnamespace = 0 OR n.nspname IN ('public', 'private'))
      AND acl.privilege_type = 'EXECUTE'
      AND (
        acl.grantee = 0
        OR grantee_role.rolname IN ('anon', 'authenticated')
      )
  ),
  'Las funciones futuras creadas por postgres en public/private no heredan EXECUTE para PUBLIC, anon o authenticated'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relkind = 'S'
      AND (
        has_sequence_privilege('anon', c.oid, 'USAGE')
        OR has_sequence_privilege('anon', c.oid, 'SELECT')
        OR has_sequence_privilege('anon', c.oid, 'UPDATE')
      )
  )
  AND NOT EXISTS (
    SELECT 1
    FROM pg_default_acl d
    JOIN pg_namespace n ON n.oid = d.defaclnamespace
    JOIN pg_roles owner_role ON owner_role.oid = d.defaclrole
    CROSS JOIN LATERAL aclexplode(d.defaclacl) acl
    LEFT JOIN pg_roles grantee_role ON grantee_role.oid = acl.grantee
    WHERE d.defaclobjtype = 'S'
      AND n.nspname = 'public'
      AND owner_role.rolname = 'postgres'
      AND (acl.grantee = 0 OR grantee_role.rolname = 'anon')
  ),
  'anon no tiene privilegios en secuencias public actuales ni en futuras creadas por postgres'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relkind IN ('r', 'p')
      AND (
        has_table_privilege('anon', c.oid, 'SELECT')
        OR has_table_privilege('anon', c.oid, 'INSERT')
        OR has_table_privilege('anon', c.oid, 'UPDATE')
        OR has_table_privilege('anon', c.oid, 'DELETE')
        OR has_table_privilege('anon', c.oid, 'TRUNCATE')
        OR has_table_privilege('anon', c.oid, 'REFERENCES')
        OR has_table_privilege('anon', c.oid, 'TRIGGER')
      )
  ),
  'anon no tiene privilegios sobre ninguna tabla publica actual'
);

SELECT ok(
  NOT EXISTS (
    SELECT 1
    FROM pg_default_acl d
    LEFT JOIN pg_namespace n ON n.oid = d.defaclnamespace
    JOIN pg_roles owner_role ON owner_role.oid = d.defaclrole
    CROSS JOIN LATERAL aclexplode(d.defaclacl) acl
    LEFT JOIN pg_roles grantee_role ON grantee_role.oid = acl.grantee
    WHERE d.defaclobjtype = 'r'
      AND owner_role.rolname = 'postgres'
      AND (d.defaclnamespace = 0 OR n.nspname IN ('public', 'private'))
      AND (
        acl.grantee = 0
        OR grantee_role.rolname IN ('anon', 'authenticated')
      )
  ),
  'Las tablas futuras creadas por postgres no heredan privilegios de PUBLIC, anon o authenticated'
);


SELECT ok(
  NOT EXISTS (
    SELECT 1
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    JOIN pg_roles owner_role ON owner_role.oid = c.relowner
    WHERE n.nspname = 'public'
      AND c.relkind IN ('r', 'p', 'S')
      AND owner_role.rolname = 'supabase_admin'
  )
  AND NOT EXISTS (
    SELECT 1
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    JOIN pg_roles owner_role ON owner_role.oid = p.proowner
    WHERE n.nspname = 'public'
      AND owner_role.rolname = 'supabase_admin'
  ),
  'Los objetos de aplicacion en public no se crean bajo el propietario supabase_admin'
);

SELECT ok(
  EXISTS (
    SELECT 1 FROM pg_trigger
    WHERE tgname = 'trg_pri_default_roles'
      AND NOT tgisinternal
  ),
  'Existe el trigger de roles predeterminados'
);

SELECT ok(
  EXISTS (
    SELECT 1 FROM pg_trigger
    WHERE tgname = 'trg_sync_organization_member_role'
      AND NOT tgisinternal
  ),
  'Existe el trigger de sincronizacion de roles'
);

SELECT is(
  set_config('request.jwt.claim.sub',
    '25365789-46e6-4cd4-b5b0-e8b893e05cc5', true)::text,
  '25365789-46e6-4cd4-b5b0-e8b893e05cc5',
  'Se puede establecer el contexto JWT local'
);

SELECT is(
  auth.uid(),
  '25365789-46e6-4cd4-b5b0-e8b893e05cc5'::uuid,
  'auth.uid() devuelve el usuario del contexto JWT'
);

SELECT * FROM finish();

ROLLBACK;
