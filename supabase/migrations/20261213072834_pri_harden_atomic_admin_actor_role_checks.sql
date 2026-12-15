
CREATE OR REPLACE FUNCTION private.assert_org_user_admin(p_actor_id uuid, p_organization_id bigint)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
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
$$;

CREATE OR REPLACE FUNCTION public.pri_update_org_member_role_atomic(
  p_actor_id uuid,p_organization_id bigint,p_membership_id bigint,p_role_id bigint
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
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
$$;

