BEGIN;

SELECT plan(5);

SELECT ok(
  position('users.manage' in pg_get_functiondef('private.assert_org_user_admin(uuid,bigint)'::regprocedure)) > 0,
  'La administración de usuarios exige el permiso tenant users.manage'
);

SELECT ok(
  position('v_profile_role IS DISTINCT FROM ''owner''' in pg_get_functiondef('private.assert_org_user_admin(uuid,bigint)'::regprocedure)) = 0,
  'La autorización Owner no depende del rol global del perfil'
);

SELECT ok(
  position('UPDATE public.profiles SET role=' in pg_get_functiondef('public.pri_update_org_member_role_atomic(uuid,bigint,bigint,bigint)'::regprocedure)) = 0,
  'Cambiar el rol organizacional no modifica el rol global del perfil'
);

SELECT ok(
  position('El usuario tiene otro rol activo incompatible en otra organización.' in pg_get_functiondef('public.pri_update_org_member_role_atomic(uuid,bigint,bigint,bigint)'::regprocedure)) = 0,
  'Un usuario puede tener roles diferentes en organizaciones distintas'
);

SELECT ok(
  position('role=''employee''' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) > 0
  AND position('role=v_role_slug' in pg_get_functiondef('public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[])'::regprocedure)) = 0,
  'La invitación conserva employee como perfil global y asigna rol por membresía'
);

SELECT * FROM finish();
ROLLBACK;
