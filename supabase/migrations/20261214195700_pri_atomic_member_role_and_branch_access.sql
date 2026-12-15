-- Atomically update a member's identity details, tenant role and branch scope.
-- The global profiles.role remains a platform identity only.

CREATE OR REPLACE FUNCTION public.pri_update_org_member_access_atomic(
  p_actor_id uuid,
  p_organization_id bigint,
  p_membership_id bigint,
  p_full_name text,
  p_role_id bigint,
  p_branch_ids bigint[]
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
  v_actor_role text;
  v_next_slug text;
  v_old_name text;
  v_branch_ids bigint[];
  v_branch_count integer;
  v_owner_count bigint;
  v_audit_branch bigint;
BEGIN
  PERFORM 1
  FROM public.organizations o
  WHERE o.id=p_organization_id
  FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Organización inexistente.';
  END IF;

  PERFORM private.assert_org_user_admin(p_actor_id,p_organization_id);

  SELECT p.role
  INTO v_actor_role
  FROM public.profiles p
  WHERE p.id=p_actor_id
    AND p.is_active=true;

  SELECT om.user_id,om.role,om.role_id
  INTO v_user_id,v_old_role,v_old_role_id
  FROM public.organization_members om
  WHERE om.id=p_membership_id
    AND om.organization_id=p_organization_id
  FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Membresía inexistente.';
  END IF;
  IF v_user_id=p_actor_id THEN
    RAISE EXCEPTION 'No puedes editar tu propia cuenta o rol.' USING ERRCODE='42501';
  END IF;

  SELECT p.full_name
  INTO v_old_name
  FROM public.profiles p
  WHERE p.id=v_user_id
    AND p.is_active=true
  FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Perfil inexistente o inactivo.';
  END IF;

  IF p_full_name IS NULL
     OR length(btrim(p_full_name))<2
     OR length(btrim(p_full_name))>120 THEN
    RAISE EXCEPTION 'Nombre no válido.';
  END IF;

  SELECT r.slug
  INTO v_next_slug
  FROM public.roles r
  WHERE r.id=p_role_id
    AND r.organization_id=p_organization_id;
  IF v_next_slug IS NULL
     OR v_next_slug NOT IN ('owner','manager','analyst','employee') THEN
    RAISE EXCEPTION 'Rol no válido para esta organización.';
  END IF;

  IF v_old_role='owner' AND v_actor_role IS DISTINCT FROM 'super_admin' THEN
    RAISE EXCEPTION 'Solo Super Admin puede editar la cuenta Owner.' USING ERRCODE='42501';
  END IF;
  IF v_next_slug='owner' AND v_actor_role IS DISTINCT FROM 'super_admin' THEN
    RAISE EXCEPTION 'Solo Super Admin puede asignar el rol Owner.' USING ERRCODE='42501';
  END IF;

  IF v_old_role='owner' AND v_next_slug<>'owner' THEN
    SELECT count(*)
    INTO v_owner_count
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

  SELECT coalesce(array_agg(DISTINCT x ORDER BY x),'{}'::bigint[])
  INTO v_branch_ids
  FROM unnest(coalesce(p_branch_ids,'{}'::bigint[])) x;

  IF v_next_slug='owner' THEN
    IF cardinality(v_branch_ids)>0 THEN
      RAISE EXCEPTION 'Owner tiene acceso a todas las sucursales; no requiere asignaciones individuales.';
    END IF;
  ELSE
    SELECT count(*)
    INTO v_branch_count
    FROM public."Supermarkets" s
    WHERE s.organization_id=p_organization_id
      AND s.is_active=true
      AND s.id=ANY(v_branch_ids);

    IF cardinality(v_branch_ids)=0
       OR v_branch_count<>cardinality(v_branch_ids) THEN
      RAISE EXCEPTION 'Asigna al menos una sucursal activa de esta organización.';
    END IF;
  END IF;

  UPDATE public.profiles
  SET full_name=btrim(p_full_name),
      updated_at=now()
  WHERE id=v_user_id;

  UPDATE public.organization_members
  SET role=v_next_slug,
      role_id=p_role_id,
      updated_at=now()
  WHERE id=p_membership_id;

  -- Replace only this organization's branch grants. Other tenant access stays intact.
  UPDATE public.user_supermarket_access usa
  SET is_active=false
  FROM public."Supermarkets" s
  WHERE s.id=usa.supermarket_id
    AND s.organization_id=p_organization_id
    AND usa.user_id=v_user_id
    AND usa.is_active=true;

  IF v_next_slug<>'owner' THEN
    INSERT INTO public.user_supermarket_access(user_id,supermarket_id,is_active)
    SELECT v_user_id,x,true
    FROM unnest(v_branch_ids) x
    ON CONFLICT (user_id,supermarket_id)
    DO UPDATE SET is_active=true;
    v_audit_branch := v_branch_ids[1];
  ELSE
    SELECT s.id INTO v_audit_branch
    FROM public."Supermarkets" s
    WHERE s.organization_id=p_organization_id
    ORDER BY s.id
    LIMIT 1;
  END IF;

  INSERT INTO public.audit_logs(
    supermarket_id,user_id,action,table_name,record_id,old_values,new_values
  )
  VALUES(
    v_audit_branch,p_actor_id,'UPDATE_MEMBER_ACCESS','organization_members',v_user_id::text,
    jsonb_build_object(
      'full_name',v_old_name,
      'role',v_old_role,
      'role_id',v_old_role_id
    ),
    jsonb_build_object(
      'full_name',btrim(p_full_name),
      'role',v_next_slug,
      'role_id',p_role_id,
      'branch_ids',CASE WHEN v_next_slug='owner' THEN '"all"'::jsonb ELSE to_jsonb(v_branch_ids) END
    )
  );
END;
$function$;

REVOKE ALL ON FUNCTION public.pri_update_org_member_access_atomic(
  uuid,bigint,bigint,text,bigint,bigint[]
) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_update_org_member_access_atomic(
  uuid,bigint,bigint,text,bigint,bigint[]
) TO service_role;

COMMENT ON FUNCTION public.pri_update_org_member_access_atomic(
  uuid,bigint,bigint,text,bigint,bigint[]
) IS
  'Atomically updates a tenant member name, organization role and branch access while preserving global platform identity and other tenant grants.';
