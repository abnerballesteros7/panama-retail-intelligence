BEGIN;

SELECT plan(11);

SELECT ok(
  to_regprocedure('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])') IS NOT NULL,
  'Existe la RPC de registro atómico de invitaciones'
);

SELECT ok(
  (SELECT prosecdef FROM pg_proc
   WHERE oid='public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure),
  'La RPC ejecuta con privilegios controlados SECURITY DEFINER'
);

SELECT ok(
  EXISTS (
    SELECT 1 FROM pg_proc p
    WHERE p.oid='public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure
      AND EXISTS (SELECT 1 FROM unnest(coalesce(p.proconfig,ARRAY[]::text[])) s WHERE s='search_path=""')
  ),
  'La RPC fija search_path vacío'
);

SELECT ok(
  NOT has_function_privilege('anon','public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])','EXECUTE')
  AND NOT has_function_privilege('authenticated','public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])','EXECUTE')
  AND has_function_privilege('service_role','public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])','EXECUTE'),
  'Solo service_role puede ejecutar la RPC'
);

SELECT ok(
  position('on_pri_auth_user_created' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) = 0,
  'La RPC no depende de ejecutar manualmente el trigger Auth'
);

SELECT ok(
  position('v_profile_role' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0
  AND position('v_profile_active' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0,
  'La RPC inspecciona el estado del perfil bootstrap existente'
);

SELECT ok(
  position('La cuenta ya tiene un perfil PRI incompatible.' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0,
  'La RPC rechaza perfiles existentes incompatibles'
);

SELECT ok(
  position('auth.users' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0
  AND position('v_auth_email' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0,
  'La RPC verifica que el correo Auth coincida con el correo invitado'
);

SELECT ok(
  position('public.organization_members' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0
  AND position('public.user_supermarket_access' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0,
  'La RPC registra membresía y acceso a sucursales en una misma transacción'
);

SELECT ok(
  position('public.audit_logs' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0,
  'La RPC conserva el registro de auditoría'
);

SELECT ok(
  position('v_first_branch := v_branch_ids[1]' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0,
  'La auditoría usa una sucursal asignada o NULL si no hay restricción'
);

SELECT * FROM finish();
ROLLBACK;
