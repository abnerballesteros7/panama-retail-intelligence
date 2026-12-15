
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
SET search_path = ''
AS $$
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
$$;

REVOKE ALL ON FUNCTION public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[]) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_register_org_invited_user_atomic(uuid,bigint,uuid,text,text,bigint,bigint[]) TO service_role;

