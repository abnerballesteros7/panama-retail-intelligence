
CREATE OR REPLACE FUNCTION public.pri_set_platform_admin_atomic(
  p_actor_id uuid, p_target_user_id uuid, p_enabled boolean
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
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
$$;

