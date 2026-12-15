-- Keep platform identity separate from organization membership roles.
-- The global profile role is only used for Super Admin. Owner/Manager/Analyst/
-- Employee are organization membership roles and may differ across tenants.

CREATE OR REPLACE FUNCTION private.assert_org_user_admin(
  p_actor_id uuid,
  p_organization_id bigint
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
  v_profile_role text;
  v_profile_active boolean;
  v_org_active boolean;
  v_membership_role text;
  v_role_id bigint;
BEGIN
  SELECT p.role,p.is_active INTO v_profile_role,v_profile_active
  FROM public.profiles p
  WHERE p.id=p_actor_id;

  IF NOT FOUND OR v_profile_active IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'Cuenta administrativa inactiva o inexistente.' USING ERRCODE='42501';
  END IF;

  SELECT o.is_active INTO v_org_active
  FROM public.organizations o
  WHERE o.id=p_organization_id;

  IF NOT FOUND OR v_org_active IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'Organización inactiva o inexistente.' USING ERRCODE='42501';
  END IF;

  -- Platform authority is independent from tenant membership and grants no
  -- commercial data access by itself.
  IF v_profile_role='super_admin' THEN
    RETURN;
  END IF;

  SELECT om.role,om.role_id
  INTO v_membership_role,v_role_id
  FROM public.organization_members om
  JOIN public.roles r
    ON r.id=om.role_id
   AND r.organization_id=om.organization_id
  JOIN public.role_permissions rp
    ON rp.role_id=r.id
  JOIN public.permissions p
    ON p.id=rp.permission_id
   AND p.permission_key='users.manage'
  WHERE om.organization_id=p_organization_id
    AND om.user_id=p_actor_id
    AND om.is_active=true
    AND om.role='owner'
    AND r.slug='owner'
  LIMIT 1;

  IF v_role_id IS NULL OR v_membership_role IS DISTINCT FROM 'owner' THEN
    RAISE EXCEPTION 'No autorizado para administrar usuarios de esta organización.' USING ERRCODE='42501';
  END IF;
END;
$function$;

-- Organization role changes must not rewrite the global platform profile.
-- A user may be Owner in one tenant and Analyst in another.
CREATE OR REPLACE FUNCTION public.pri_update_org_member_role_atomic(
  p_actor_id uuid,
  p_organization_id bigint,
  p_membership_id bigint,
  p_role_id bigint
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
  v_user_id uuid;
  v_old_role text;
  v_old_role_id bigint;
  v_profile_role text;
  v_next_slug text;
  v_actor_role text;
  v_owner_count bigint;
  v_audit_branch bigint;
BEGIN
  PERFORM 1 FROM public.organizations o
  WHERE o.id=p_organization_id
  FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Organización inexistente.'; END IF;

  PERFORM private.assert_org_user_admin(p_actor_id,p_organization_id);
  SELECT p.role INTO v_actor_role
  FROM public.profiles p
  WHERE p.id=p_actor_id AND p.is_active=true;

  SELECT om.user_id,om.role,om.role_id
  INTO v_user_id,v_old_role,v_old_role_id
  FROM public.organization_members om
  WHERE om.id=p_membership_id
    AND om.organization_id=p_organization_id
  FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Membresía inexistente.'; END IF;
  IF v_user_id=p_actor_id THEN
    RAISE EXCEPTION 'No puedes modificar tu propio rol.' USING ERRCODE='42501';
  END IF;

  SELECT p.role INTO v_profile_role
  FROM public.profiles p
  WHERE p.id=v_user_id
  FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Perfil inexistente.'; END IF;

  IF v_old_role='owner' AND v_actor_role IS DISTINCT FROM 'super_admin' THEN
    RAISE EXCEPTION 'Solo Super Admin puede modificar la cuenta Owner.' USING ERRCODE='42501';
  END IF;

  SELECT r.slug INTO v_next_slug
  FROM public.roles r
  WHERE r.id=p_role_id
    AND r.organization_id=p_organization_id;
  IF v_next_slug IS NULL OR v_next_slug NOT IN ('owner','manager','analyst','employee') THEN
    RAISE EXCEPTION 'Rol no válido para esta organización.';
  END IF;

  IF v_actor_role IS DISTINCT FROM 'super_admin'
     AND v_next_slug NOT IN ('manager','analyst','employee') THEN
    RAISE EXCEPTION 'No puedes asignar ese rol.' USING ERRCODE='42501';
  END IF;

  IF v_old_role='owner' AND v_next_slug<>'owner' THEN
    SELECT count(*) INTO v_owner_count
    FROM public.organization_members om
    JOIN public.profiles p
      ON p.id=om.user_id
     AND p.is_active=true
    WHERE om.organization_id=p_organization_id
      AND om.role='owner'
      AND om.is_active=true;
    IF v_owner_count<=1 THEN
      RAISE EXCEPTION 'No puedes retirar al último Owner activo.';
    END IF;
  END IF;

  -- Deliberately no cross-organization role equality check: the role is
  -- defined by each organization_members row, not by profiles.role.
  UPDATE public.organization_members
  SET role=v_next_slug,
      role_id=p_role_id,
      updated_at=now()
  WHERE id=p_membership_id;

  SELECT s.id INTO v_audit_branch
  FROM public."Supermarkets" s
  WHERE s.organization_id=p_organization_id
  ORDER BY s.id
  LIMIT 1;

  INSERT INTO public.audit_logs(
    supermarket_id,user_id,action,table_name,record_id,old_values,new_values
  )
  VALUES(
    v_audit_branch,p_actor_id,'UPDATE_ROLE','organization_members',v_user_id::text,
    jsonb_build_object('role',v_old_role,'role_id',v_old_role_id),
    jsonb_build_object('role',v_next_slug,'role_id',p_role_id)
  );
END;
$function$;

-- The invitation RPC accepts the Auth trigger's employee bootstrap profile
-- and keeps the global profile role employee after creating the tenant role.
CREATE OR REPLACE FUNCTION public.pri_register_org_invited_user_atomic(
  p_actor_id uuid,
  p_organization_id bigint,
  p_new_user_id uuid,
  p_full_name text,
  p_email text,
  p_role_id bigint,
  p_branch_ids bigint[]
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
  v_role_slug text;
  v_actor_role text;
  v_profile_role text;
  v_profile_active boolean;
  v_auth_email text;
  v_branch_ids bigint[];
  v_branch_count integer;
  v_first_branch bigint;
BEGIN
  PERFORM 1 FROM public.organizations o
  WHERE o.id=p_organization_id
  FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Organización inexistente.';
  END IF;

  PERFORM private.assert_org_user_admin(p_actor_id,p_organization_id);
  SELECT p.role INTO v_actor_role
  FROM public.profiles p
  WHERE p.id=p_actor_id AND p.is_active=true;

  IF p_new_user_id IS NULL
     OR p_full_name IS NULL
     OR length(btrim(p_full_name))<2
     OR length(btrim(p_full_name))>120 THEN
    RAISE EXCEPTION 'Datos de usuario invitado no válidos.';
  END IF;

  IF p_email IS NULL OR length(btrim(p_email))>254 OR position('@' in p_email)=0 THEN
    RAISE EXCEPTION 'Correo electrónico no válido.';
  END IF;

  SELECT lower(u.email) INTO v_auth_email
  FROM auth.users u
  WHERE u.id=p_new_user_id;
  IF v_auth_email IS NULL OR v_auth_email<>lower(btrim(p_email)) THEN
    RAISE EXCEPTION 'La cuenta de autenticación no coincide con el correo invitado.';
  END IF;

  SELECT r.slug INTO v_role_slug
  FROM public.roles r
  WHERE r.id=p_role_id AND r.organization_id=p_organization_id;
  IF v_role_slug IS NULL OR v_role_slug NOT IN ('owner','manager','analyst','employee') THEN
    RAISE EXCEPTION 'Rol no válido para esta organización.';
  END IF;
  IF v_actor_role IS DISTINCT FROM 'super_admin'
     AND v_role_slug NOT IN ('manager','analyst','employee') THEN
    RAISE EXCEPTION 'No puedes invitar usuarios con ese rol.' USING ERRCODE='42501';
  END IF;

  SELECT coalesce(array_agg(DISTINCT x ORDER BY x),'{}'::bigint[])
  INTO v_branch_ids
  FROM unnest(coalesce(p_branch_ids,'{}'::bigint[])) x;

  SELECT count(*) INTO v_branch_count
  FROM public."Supermarkets" s
  WHERE s.organization_id=p_organization_id
    AND s.is_active=true
    AND s.id=ANY(v_branch_ids);

  IF v_role_slug<>'owner'
     AND (cardinality(v_branch_ids)=0 OR v_branch_count<>cardinality(v_branch_ids)) THEN
    RAISE EXCEPTION 'Asigna al menos una sucursal activa de esta organización.';
  END IF;
  IF v_role_slug='owner'
     AND cardinality(v_branch_ids)>0
     AND v_branch_count<>cardinality(v_branch_ids) THEN
    RAISE EXCEPTION 'Una sucursal no pertenece a esta organización o está inactiva.';
  END IF;

  IF EXISTS (
    SELECT 1 FROM public.organization_members om
    WHERE om.user_id=p_new_user_id
      AND om.organization_id=p_organization_id
  ) THEN
    RAISE EXCEPTION 'El usuario ya tiene una membresía en esta organización.';
  END IF;

  -- The auth trigger is expected to have inserted an employee bootstrap
  -- profile. Accept only that state; do not overwrite an established account.
  SELECT p.role,p.is_active
  INTO v_profile_role,v_profile_active
  FROM public.profiles p
  WHERE p.id=p_new_user_id
  FOR UPDATE;

  IF FOUND THEN
    IF v_profile_role IS DISTINCT FROM 'employee' OR v_profile_active IS DISTINCT FROM true THEN
      RAISE EXCEPTION 'La cuenta ya tiene un perfil PRI incompatible.';
    END IF;
  ELSE
    INSERT INTO public.profiles(id,full_name,role,is_active,updated_at)
    VALUES(p_new_user_id,btrim(p_full_name),'employee',true,now());
  END IF;

  v_first_branch := v_branch_ids[1];

  UPDATE public.profiles
  SET full_name=btrim(p_full_name),
      role='employee',
      is_active=true,
      supermarket_id=v_first_branch,
      updated_at=now()
  WHERE id=p_new_user_id;

  INSERT INTO public.organization_members(organization_id,user_id,role,role_id,is_active)
  VALUES(p_organization_id,p_new_user_id,v_role_slug,p_role_id,true);

  IF cardinality(v_branch_ids)>0 THEN
    INSERT INTO public.user_supermarket_access(user_id,supermarket_id,is_active)
    SELECT p_new_user_id,x,true
    FROM unnest(v_branch_ids) x;
  END IF;

  -- Attribute the audit event to one of the branches actually assigned
  -- to the invited user. For an Owner invitation with no branch restriction,
  -- keep supermarket_id NULL rather than logging against an unrelated branch.

  INSERT INTO public.audit_logs(
    supermarket_id,user_id,action,table_name,record_id,old_values,new_values
  )
  VALUES(
    v_first_branch,p_actor_id,'INVITE','organization_members',p_new_user_id::text,NULL,
    jsonb_build_object(
      'email',lower(btrim(p_email)),
      'role',v_role_slug,
      'branch_ids',v_branch_ids
    )
  );
END;
$function$;

REVOKE ALL ON FUNCTION public.pri_register_org_invited_user_atomic(
  uuid,bigint,uuid,text,text,bigint,bigint[]
) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_register_org_invited_user_atomic(
  uuid,bigint,uuid,text,text,bigint,bigint[]
) TO service_role;

COMMENT ON FUNCTION public.pri_register_org_invited_user_atomic(
  uuid,bigint,uuid,text,text,bigint,bigint[]
) IS
  'Atomically attaches a newly invited Auth user to an organization, accepting only the active employee bootstrap profile created by the auth.users trigger.';

