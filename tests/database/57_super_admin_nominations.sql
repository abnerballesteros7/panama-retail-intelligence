BEGIN;
SELECT plan(12);

SELECT has_table(
  'public', 'super_admin_nominations',
  'Existe la tabla de propuestas de Super Admin'
);
SELECT has_column(
  'public', 'super_admin_nominations', 'requested_by',
  'Cada propuesta identifica al Owner solicitante'
);
SELECT has_column(
  'public', 'super_admin_nominations', 'reviewed_by',
  'Cada decisión identifica al Super Admin revisor'
);
SELECT ok(
  (SELECT c.relrowsecurity FROM pg_class c
   WHERE c.oid='public.super_admin_nominations'::regclass),
  'RLS está habilitado en propuestas'
);
SELECT has_index(
  'public', 'super_admin_nominations',
  'super_admin_nominations_active_email_uidx',
  'Existe unicidad de correo para propuestas activas'
);
SELECT has_trigger(
  'public', 'super_admin_nominations',
  'trg_validate_super_admin_nomination',
  'El trigger valida Owner y organización al insertar'
);
SELECT has_trigger(
  'public', 'super_admin_nominations',
  'trg_audit_super_admin_nomination',
  'El trigger registra eventos de nombramiento'
);
SELECT has_function(
  'public', 'claim_super_admin_nomination',
  ARRAY['bigint'],
  'Existe el claim atómico para el flujo privilegiado'
);
SELECT ok(
  NOT has_function_privilege(
    'anon', 'public.claim_super_admin_nomination(bigint)', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated', 'public.claim_super_admin_nomination(bigint)', 'EXECUTE'
  )
  AND has_function_privilege(
    'service_role', 'public.claim_super_admin_nomination(bigint)', 'EXECUTE'
  ),
  'Solo service_role puede reclamar una propuesta'
);
SELECT ok(
  NOT has_function_privilege(
    'anon', 'public.reopen_super_admin_nomination_if_no_auth_user(bigint)', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated', 'public.reopen_super_admin_nomination_if_no_auth_user(bigint)', 'EXECUTE'
  )
  AND has_function_privilege(
    'service_role', 'public.reopen_super_admin_nomination_if_no_auth_user(bigint)', 'EXECUTE'
  ),
  'Solo service_role puede recuperar una propuesta tras verificar Auth'
);
SELECT ok(
  NOT has_function_privilege(
    'anon',
    'public.finalize_super_admin_nomination(bigint,uuid,uuid,boolean,text)',
    'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated',
    'public.finalize_super_admin_nomination(bigint,uuid,uuid,boolean,text)',
    'EXECUTE'
  )
  AND has_function_privilege(
    'service_role',
    'public.finalize_super_admin_nomination(bigint,uuid,uuid,boolean,text)',
    'EXECUTE'
  ),
  'Solo service_role puede finalizar un nombramiento global'
);
SELECT ok(
  has_table_privilege('authenticated', 'public.super_admin_nominations', 'SELECT')
  AND has_table_privilege('authenticated', 'public.super_admin_nominations', 'INSERT')
  AND NOT has_table_privilege('authenticated', 'public.super_admin_nominations', 'UPDATE')
  AND NOT has_table_privilege('authenticated', 'public.super_admin_nominations', 'DELETE'),
  'Authenticated solo tiene SELECT e INSERT directos'
);

SELECT * FROM finish();
ROLLBACK;
