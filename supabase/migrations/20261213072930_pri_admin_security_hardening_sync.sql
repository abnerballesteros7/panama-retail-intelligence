-- Source-controlled consolidated definitions for PRI administrative security RPCs.
-- Applied in production on 2026-12-13; service_role is the only caller.

CREATE OR REPLACE FUNCTION private.assert_org_user_admin(p_actor_id uuid, p_organization_id bigint)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
  v_profile_role text;
  v_profile_active boolean;
  v_org_active boolean;
  v_role_id bigint;
BEGIN
  SELECT p.role,p.is_active INTO v_profile_role,v_profile_active
  FROM public.profiles p WHERE p.id=p_actor_id;
  IF NOT FOUND OR v_profile_active IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'Cuenta administrativa inactiva o inexistente.' USING ERRCODE='42501';
  END IF;

  SELECT o.is_active INTO v_org_active
  FROM public.organizations o WHERE o.id=p_organization_id;
  IF NOT FOUND OR v_org_active IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'Organización inactiva o inexistente.' USING ERRCODE='42501';
  END IF;

  IF v_profile_role='super_admin' THEN RETURN; END IF;
  IF v_profile_role IS DISTINCT FROM 'owner' THEN
    RAISE EXCEPTION 'No autorizado para administrar esta organización.' USING ERRCODE='42501';
  END IF;

  SELECT om.role_id INTO v_role_id
  FROM public.organization_members om
  JOIN public.roles r ON r.id=om.role_id AND r.organization_id=om.organization_id
  JOIN public.role_permissions rp ON rp.role_id=r.id
  JOIN public.permissions p ON p.id=rp.permission_id AND p.permission_key='organization.manage'
  WHERE om.organization_id=p_organization_id AND om.user_id=p_actor_id
    AND om.is_active=true AND om.role='owner' AND r.slug='owner'
  LIMIT 1;
  IF v_role_id IS NULL THEN
    RAISE EXCEPTION 'No autorizado para administrar esta organización.' USING ERRCODE='42501';
  END IF;
END;
$function$


CREATE OR REPLACE FUNCTION public.pri_register_org_invited_user_atomic(p_actor_id uuid, p_organization_id bigint, p_new_user_id uuid, p_full_name text, p_email text, p_role_id bigint, p_branch_ids bigint[])
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
  v_role_slug text;
  v_actor_role text;
  v_branch_ids bigint[];
  v_branch_count integer;
  v_first_branch bigint;
BEGIN
  PERFORM 1 FROM public.organizations o WHERE o.id=p_organization_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Organización inexistente.'; END IF;
  PERFORM private.assert_org_user_admin(p_actor_id,p_organization_id);
  SELECT p.role INTO v_actor_role FROM public.profiles p WHERE p.id=p_actor_id;

  IF p_new_user_id IS NULL OR p_full_name IS NULL OR length(btrim(p_full_name))<2 OR length(btrim(p_full_name))>120 THEN
    RAISE EXCEPTION 'Datos de usuario invitado no válidos.';
  END IF;
  IF p_email IS NULL OR length(btrim(p_email))>254 OR position('@' in p_email)=0 THEN
    RAISE EXCEPTION 'Correo electrónico no válido.';
  END IF;
  SELECT r.slug INTO v_role_slug FROM public.roles r
  WHERE r.id=p_role_id AND r.organization_id=p_organization_id;
  IF v_role_slug IS NULL OR v_role_slug NOT IN ('owner','manager','analyst','employee') THEN
    RAISE EXCEPTION 'Rol no válido para esta organización.';
  END IF;
  IF v_actor_role IS DISTINCT FROM 'super_admin' AND v_role_slug NOT IN ('manager','analyst','employee') THEN
    RAISE EXCEPTION 'No puedes invitar usuarios con ese rol.' USING ERRCODE='42501';
  END IF;

  SELECT coalesce(array_agg(DISTINCT x ORDER BY x),'{}'::bigint[]) INTO v_branch_ids
  FROM unnest(coalesce(p_branch_ids,'{}'::bigint[])) x;
  SELECT count(*) INTO v_branch_count FROM public."Supermarkets" s
  WHERE s.organization_id=p_organization_id AND s.is_active=true AND s.id=ANY(v_branch_ids);
  IF v_role_slug<>'owner' AND (cardinality(v_branch_ids)=0 OR v_branch_count<>cardinality(v_branch_ids)) THEN
    RAISE EXCEPTION 'Asigna al menos una sucursal activa de esta organización.';
  END IF;
  IF v_role_slug='owner' AND cardinality(v_branch_ids)>0 AND v_branch_count<>cardinality(v_branch_ids) THEN
    RAISE EXCEPTION 'Una sucursal no pertenece a esta organización o está inactiva.';
  END IF;

  IF EXISTS (SELECT 1 FROM public.profiles p WHERE p.id=p_new_user_id) OR
     EXISTS (SELECT 1 FROM public.organization_members om WHERE om.user_id=p_new_user_id AND om.organization_id=p_organization_id) THEN
    RAISE EXCEPTION 'El usuario ya tiene un perfil o membresía en esta organización.';
  END IF;

  v_first_branch := v_branch_ids[1];
  INSERT INTO public.profiles(id,full_name,role,is_active,supermarket_id,updated_at)
  VALUES(p_new_user_id,btrim(p_full_name),v_role_slug,true,v_first_branch,now());

  INSERT INTO public.organization_members(organization_id,user_id,role,role_id,is_active)
  VALUES(p_organization_id,p_new_user_id,v_role_slug,p_role_id,true);

  IF cardinality(v_branch_ids)>0 THEN
    INSERT INTO public.user_supermarket_access(user_id,supermarket_id,is_active)
    SELECT p_new_user_id,x,true FROM unnest(v_branch_ids) x;
  END IF;

  SELECT s.id INTO v_first_branch FROM public."Supermarkets" s
  WHERE s.organization_id=p_organization_id ORDER BY s.id LIMIT 1;
  INSERT INTO public.audit_logs(supermarket_id,user_id,action,table_name,record_id,old_values,new_values)
  VALUES(v_first_branch,p_actor_id,'INVITE','organization_members',p_new_user_id::text,NULL,
    jsonb_build_object('email',lower(btrim(p_email)),'role',v_role_slug,'branch_ids',v_branch_ids));
END;
$function$


CREATE OR REPLACE FUNCTION public.pri_set_org_member_active_atomic(p_actor_id uuid, p_organization_id bigint, p_membership_id bigint, p_is_active boolean)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
  v_user_id uuid;
  v_role text;
  v_old_active boolean;
  v_owner_count bigint;
  v_audit_branch bigint;
BEGIN
  PERFORM 1 FROM public.organizations o WHERE o.id=p_organization_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Organización inexistente.'; END IF;
  PERFORM private.assert_org_user_admin(p_actor_id,p_organization_id);

  SELECT om.user_id,om.role,om.is_active INTO v_user_id,v_role,v_old_active
  FROM public.organization_members om
  WHERE om.id=p_membership_id AND om.organization_id=p_organization_id
  FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Membresía inexistente.'; END IF;
  IF v_user_id=p_actor_id THEN RAISE EXCEPTION 'No puedes modificar tu propio acceso.' USING ERRCODE='42501'; END IF;
  IF v_role='owner' AND (SELECT p.role FROM public.profiles p WHERE p.id=p_actor_id) <> 'super_admin' THEN
    RAISE EXCEPTION 'Solo Super Admin puede administrar la cuenta Owner.' USING ERRCODE='42501';
  END IF;

  IF v_role='owner' AND v_old_active=true AND p_is_active=false THEN
    SELECT count(*) INTO v_owner_count
    FROM public.organization_members om
    JOIN public.profiles p ON p.id=om.user_id AND p.is_active=true
    WHERE om.organization_id=p_organization_id AND om.role='owner' AND om.is_active=true;
    IF v_owner_count <= 1 THEN RAISE EXCEPTION 'No puedes suspender al último Owner activo.'; END IF;
  END IF;

  UPDATE public.organization_members SET is_active=p_is_active,updated_at=now() WHERE id=p_membership_id;
  SELECT s.id INTO v_audit_branch FROM public."Supermarkets" s
  WHERE s.organization_id=p_organization_id ORDER BY s.id LIMIT 1;
  INSERT INTO public.audit_logs(supermarket_id,user_id,action,table_name,record_id,old_values,new_values)
  VALUES(v_audit_branch,p_actor_id,CASE WHEN p_is_active THEN 'ACTIVATE_MEMBERSHIP' ELSE 'SUSPEND_MEMBERSHIP' END,
    'organization_members',v_user_id::text,jsonb_build_object('is_active',v_old_active),jsonb_build_object('is_active',p_is_active));
END;
$function$


CREATE OR REPLACE FUNCTION public.pri_set_platform_admin_atomic(p_actor_id uuid, p_target_user_id uuid, p_enabled boolean)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
  v_actor_role text;
  v_target_role text;
  v_target_active boolean;
  v_next_role text;
  v_roles text[];
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(781213,1);
  SELECT p.role INTO v_actor_role FROM public.profiles p
  WHERE p.id=p_actor_id AND p.is_active=true;
  IF v_actor_role IS DISTINCT FROM 'super_admin' THEN
    RAISE EXCEPTION 'Solo un Super Admin activo puede cambiar privilegios de plataforma.' USING ERRCODE='42501';
  END IF;
  IF p_target_user_id IS NULL OR p_target_user_id=p_actor_id THEN
    RAISE EXCEPTION 'No puedes cambiar tu propio nivel de Super Admin.' USING ERRCODE='42501';
  END IF;

  PERFORM 1 FROM public.organizations o
  WHERE o.id IN (SELECT om.organization_id FROM public.organization_members om WHERE om.user_id=p_target_user_id AND om.is_active=true)
  ORDER BY o.id FOR UPDATE;

  SELECT p.role,p.is_active INTO v_target_role,v_target_active
  FROM public.profiles p WHERE p.id=p_target_user_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Perfil inexistente.'; END IF;
  IF p_enabled AND v_target_active IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'Solo puedes conceder privilegios a una cuenta activa.';
  END IF;

  IF NOT p_enabled THEN
    IF v_target_role='super_admin' AND
       (SELECT count(*) FROM public.profiles p WHERE p.role='super_admin' AND p.is_active=true) <= 1 THEN
      RAISE EXCEPTION 'No puedes retirar al último Super Admin activo.';
    END IF;
    SELECT array_agg(DISTINCT om.role ORDER BY om.role) INTO v_roles
    FROM public.organization_members om WHERE om.user_id=p_target_user_id AND om.is_active=true;
    IF coalesce(cardinality(v_roles),0)>1 THEN
      RAISE EXCEPTION 'El usuario tiene roles distintos en varias organizaciones; revisa su identidad primero.';
    END IF;
    v_next_role := coalesce(v_roles[1],'employee');

    IF EXISTS (
      SELECT 1 FROM public.organization_members target_member
      WHERE target_member.user_id=p_target_user_id AND target_member.is_active=true AND target_member.role='owner'
        AND (SELECT count(*) FROM public.organization_members other
             JOIN public.profiles p ON p.id=other.user_id AND p.is_active=true
             WHERE other.organization_id=target_member.organization_id AND other.role='owner' AND other.is_active=true) <= 1
    ) THEN
      RAISE EXCEPTION 'No puedes retirar privilegios al último Owner activo de una organización.';
    END IF;
  ELSE
    v_next_role := 'super_admin';
  END IF;

  UPDATE public.profiles SET role=CASE WHEN p_enabled THEN 'super_admin' ELSE v_next_role END,updated_at=now()
  WHERE id=p_target_user_id;

  INSERT INTO public.audit_logs(supermarket_id,user_id,action,table_name,record_id,old_values,new_values)
  VALUES(NULL,p_actor_id,CASE WHEN p_enabled THEN 'GRANT_SUPER_ADMIN' ELSE 'REVOKE_SUPER_ADMIN' END,
    'profiles',p_target_user_id::text,jsonb_build_object('role',v_target_role),
    jsonb_build_object('role',CASE WHEN p_enabled THEN 'super_admin' ELSE v_next_role END));
END;
$function$


CREATE OR REPLACE FUNCTION public.pri_set_profile_active_atomic(p_actor_id uuid, p_target_user_id uuid, p_is_active boolean)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
  v_actor_role text;
  v_target_role text;
  v_old_active boolean;
  v_org_id bigint;
  v_audit_branch bigint;
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(781213,1);
  SELECT p.role INTO v_actor_role FROM public.profiles p
  WHERE p.id=p_actor_id AND p.is_active=true;
  IF v_actor_role <> 'super_admin' THEN
    RAISE EXCEPTION 'Solo un Super Admin activo puede suspender cuentas globales.' USING ERRCODE='42501';
  END IF;
  IF p_target_user_id IS NULL OR p_target_user_id=p_actor_id THEN
    RAISE EXCEPTION 'No puedes suspender tu propia cuenta.' USING ERRCODE='42501';
  END IF;

  PERFORM 1 FROM public.organizations o
  WHERE o.id IN (SELECT om.organization_id FROM public.organization_members om WHERE om.user_id=p_target_user_id AND om.is_active=true)
  ORDER BY o.id FOR UPDATE;

  SELECT p.role,p.is_active INTO v_target_role,v_old_active
  FROM public.profiles p WHERE p.id=p_target_user_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Perfil inexistente.'; END IF;

  IF NOT p_is_active AND v_old_active=true THEN
    IF v_target_role='super_admin' AND
       (SELECT count(*) FROM public.profiles p WHERE p.role='super_admin' AND p.is_active=true) <= 1 THEN
      RAISE EXCEPTION 'No puedes suspender al último Super Admin activo.';
    END IF;
    FOR v_org_id IN
      SELECT om.organization_id FROM public.organization_members om
      WHERE om.user_id=p_target_user_id AND om.role='owner' AND om.is_active=true
      ORDER BY om.organization_id
    LOOP
      IF (SELECT count(*) FROM public.organization_members om
          JOIN public.profiles p ON p.id=om.user_id AND p.is_active=true
          WHERE om.organization_id=v_org_id AND om.role='owner' AND om.is_active=true) <= 1 THEN
        RAISE EXCEPTION 'No puedes suspender al último Owner activo de una organización.';
      END IF;
    END LOOP;
  END IF;

  UPDATE public.profiles SET is_active=p_is_active,updated_at=now() WHERE id=p_target_user_id;
  SELECT s.id INTO v_audit_branch
  FROM public."Supermarkets" s
  JOIN public.organization_members om ON om.organization_id=s.organization_id
  WHERE om.user_id=p_target_user_id ORDER BY s.id LIMIT 1;
  INSERT INTO public.audit_logs(supermarket_id,user_id,action,table_name,record_id,old_values,new_values)
  VALUES(v_audit_branch,p_actor_id,CASE WHEN p_is_active THEN 'ACTIVATE_PROFILE' ELSE 'SUSPEND_PROFILE' END,
    'profiles',p_target_user_id::text,jsonb_build_object('is_active',v_old_active),
    jsonb_build_object('is_active',p_is_active));
END;
$function$


CREATE OR REPLACE FUNCTION public.pri_update_org_member_role_atomic(p_actor_id uuid, p_organization_id bigint, p_membership_id bigint, p_role_id bigint)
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
  PERFORM 1 FROM public.organizations o WHERE o.id=p_organization_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Organización inexistente.'; END IF;
  PERFORM private.assert_org_user_admin(p_actor_id,p_organization_id);
  SELECT p.role INTO v_actor_role FROM public.profiles p WHERE p.id=p_actor_id;

  SELECT om.user_id,om.role,om.role_id INTO v_user_id,v_old_role,v_old_role_id
  FROM public.organization_members om
  WHERE om.id=p_membership_id AND om.organization_id=p_organization_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Membresía inexistente.'; END IF;
  IF v_user_id=p_actor_id THEN RAISE EXCEPTION 'No puedes modificar tu propio rol.' USING ERRCODE='42501'; END IF;

  SELECT p.role INTO v_profile_role FROM public.profiles p WHERE p.id=v_user_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Perfil inexistente.'; END IF;
  IF v_old_role='owner' AND v_actor_role IS DISTINCT FROM 'super_admin' THEN
    RAISE EXCEPTION 'Solo Super Admin puede modificar la cuenta Owner.' USING ERRCODE='42501';
  END IF;

  SELECT r.slug INTO v_next_slug FROM public.roles r
  WHERE r.id=p_role_id AND r.organization_id=p_organization_id;
  IF v_next_slug IS NULL OR v_next_slug NOT IN ('owner','manager','analyst','employee') THEN
    RAISE EXCEPTION 'Rol no válido para esta organización.';
  END IF;
  IF v_actor_role IS DISTINCT FROM 'super_admin' AND v_next_slug NOT IN ('manager','analyst','employee') THEN
    RAISE EXCEPTION 'No puedes asignar ese rol.' USING ERRCODE='42501';
  END IF;

  IF v_old_role='owner' AND v_next_slug<>'owner' THEN
    SELECT count(*) INTO v_owner_count
    FROM public.organization_members om
    JOIN public.profiles p ON p.id=om.user_id AND p.is_active=true
    WHERE om.organization_id=p_organization_id AND om.role='owner' AND om.is_active=true;
    IF v_owner_count<=1 THEN RAISE EXCEPTION 'No puedes retirar al último Owner activo.'; END IF;
  END IF;

  IF v_profile_role IS DISTINCT FROM 'super_admin' AND EXISTS (
    SELECT 1 FROM public.organization_members om
    WHERE om.user_id=v_user_id AND om.is_active=true AND om.id<>p_membership_id AND om.role<>v_next_slug
  ) THEN
    RAISE EXCEPTION 'El usuario tiene otro rol activo incompatible en otra organización.';
  END IF;

  UPDATE public.organization_members SET role_id=p_role_id,updated_at=now() WHERE id=p_membership_id;
  IF v_profile_role IS DISTINCT FROM 'super_admin' THEN
    UPDATE public.profiles SET role=v_next_slug,updated_at=now() WHERE id=v_user_id;
  END IF;

  SELECT s.id INTO v_audit_branch FROM public."Supermarkets" s
  WHERE s.organization_id=p_organization_id ORDER BY s.id LIMIT 1;
  INSERT INTO public.audit_logs(supermarket_id,user_id,action,table_name,record_id,old_values,new_values)
  VALUES(v_audit_branch,p_actor_id,'UPDATE_ROLE','organization_members',v_user_id::text,
    jsonb_build_object('role',v_old_role,'role_id',v_old_role_id),
    jsonb_build_object('role',v_next_slug,'role_id',p_role_id));
END;
$function$


CREATE OR REPLACE FUNCTION public.pri_update_org_user_atomic(p_actor_id uuid, p_organization_id bigint, p_membership_id bigint, p_full_name text, p_branch_ids bigint[])
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
  v_user_id uuid;
  v_role text;
  v_old_name text;
  v_org_branch_ids bigint[];
  v_selected_count integer;
  v_audit_branch bigint;
BEGIN
  PERFORM 1 FROM public.organizations o WHERE o.id=p_organization_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Organización inexistente.'; END IF;
  PERFORM private.assert_org_user_admin(p_actor_id,p_organization_id);

  IF p_full_name IS NULL OR length(btrim(p_full_name)) < 2 OR length(btrim(p_full_name)) > 120 THEN
    RAISE EXCEPTION 'Nombre no válido.';
  END IF;

  SELECT om.user_id, om.role INTO v_user_id, v_role
  FROM public.organization_members om
  WHERE om.id=p_membership_id AND om.organization_id=p_organization_id
  FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Membresía inexistente.'; END IF;
  IF v_user_id=p_actor_id THEN RAISE EXCEPTION 'No puedes editar tu propia cuenta.' USING ERRCODE='42501'; END IF;

  SELECT p.full_name INTO v_old_name FROM public.profiles p WHERE p.id=v_user_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Perfil inexistente.'; END IF;

  IF v_role='owner' AND NOT EXISTS (SELECT 1 FROM public.profiles p WHERE p.id=p_actor_id AND p.role='super_admin' AND p.is_active=true) THEN
    RAISE EXCEPTION 'Solo Super Admin puede editar la cuenta Owner.' USING ERRCODE='42501';
  END IF;

  UPDATE public.profiles SET full_name=btrim(p_full_name), updated_at=now() WHERE id=v_user_id;

  IF v_role <> 'owner' THEN
    SELECT coalesce(array_agg(s.id ORDER BY s.id),'{}'::bigint[]) INTO v_org_branch_ids
    FROM public."Supermarkets" s WHERE s.organization_id=p_organization_id;
    SELECT count(DISTINCT s.id) INTO v_selected_count
    FROM public."Supermarkets" s
    WHERE s.organization_id=p_organization_id AND s.is_active=true
      AND s.id = ANY(coalesce(p_branch_ids,'{}'::bigint[]));
    IF coalesce(cardinality(p_branch_ids),0)=0 OR v_selected_count <> (SELECT count(DISTINCT x) FROM unnest(p_branch_ids) x) THEN
      RAISE EXCEPTION 'Selecciona al menos una sucursal activa de esta organización.';
    END IF;

    UPDATE public.user_supermarket_access usa
    SET is_active=false
    WHERE usa.user_id=v_user_id
      AND usa.supermarket_id = ANY(v_org_branch_ids)
      AND NOT (usa.supermarket_id = ANY(p_branch_ids));

    INSERT INTO public.user_supermarket_access(user_id,supermarket_id,is_active)
    SELECT v_user_id, x, true FROM (SELECT DISTINCT unnest(p_branch_ids) AS x) chosen
    ON CONFLICT (user_id,supermarket_id) DO UPDATE SET is_active=true;
  END IF;

  SELECT s.id INTO v_audit_branch FROM public."Supermarkets" s
  WHERE s.organization_id=p_organization_id ORDER BY s.id LIMIT 1;
  INSERT INTO public.audit_logs(supermarket_id,user_id,action,table_name,record_id,old_values,new_values)
  VALUES(v_audit_branch,p_actor_id,'UPDATE_USER','organization_members',v_user_id::text,
    jsonb_build_object('full_name',v_old_name),
    jsonb_build_object('full_name',btrim(p_full_name),'branch_ids',CASE WHEN v_role='owner' THEN '"all"'::jsonb ELSE to_jsonb(p_branch_ids) END));
END;
$function$


REVOKE ALL ON FUNCTION private.assert_org_user_admin(uuid,bigint) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION private.assert_org_user_admin(uuid,bigint) TO service_role;
REVOKE ALL ON FUNCTION public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[]) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[]) TO service_role;
REVOKE ALL ON FUNCTION public.pri_update_org_user_atomic(uuid,bigint,bigint,text,bigint[]) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_update_org_user_atomic(uuid,bigint,bigint,text,bigint[]) TO service_role;
REVOKE ALL ON FUNCTION public.pri_update_org_member_role_atomic(uuid,bigint,bigint,bigint) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_update_org_member_role_atomic(uuid,bigint,bigint,bigint) TO service_role;
REVOKE ALL ON FUNCTION public.pri_set_org_member_active_atomic(uuid,bigint,bigint,boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_set_org_member_active_atomic(uuid,bigint,bigint,boolean) TO service_role;
REVOKE ALL ON FUNCTION public.pri_set_platform_admin_atomic(uuid,uuid,boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_set_platform_admin_atomic(uuid,uuid,boolean) TO service_role;
REVOKE ALL ON FUNCTION public.pri_set_profile_active_atomic(uuid,uuid,boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_set_profile_active_atomic(uuid,uuid,boolean) TO service_role;
