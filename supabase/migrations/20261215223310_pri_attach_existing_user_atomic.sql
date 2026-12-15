BEGIN;

CREATE OR REPLACE FUNCTION private.pri_attach_existing_user_atomic(
    p_actor_id uuid,
    p_organization_id bigint,
    p_existing_user_id uuid,
    p_role_id bigint,
    p_branch_ids bigint[]
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_actor_role text;
    v_target_role text;
    v_target_platform_role text;
    v_branch_ids bigint[];
    v_branch_count integer;
    v_audit_branch bigint;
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
    WHERE p.id=p_actor_id AND p.is_active IS TRUE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Cuenta administrativa inactiva o inexistente.' USING ERRCODE='42501';
    END IF;

    IF p_existing_user_id IS NULL OR p_existing_user_id=p_actor_id THEN
        RAISE EXCEPTION 'Selecciona una cuenta existente distinta a la cuenta administradora.' USING ERRCODE='42501';
    END IF;

    SELECT p.role INTO v_target_platform_role
    FROM public.profiles p
    WHERE p.id=p_existing_user_id AND p.is_active IS TRUE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'La cuenta existente no tiene un perfil PRI activo.' USING ERRCODE='42501';
    END IF;
    IF v_target_platform_role='super_admin' THEN
        RAISE EXCEPTION 'Las cuentas Super Admin no se pueden convertir en miembros de una organización desde este flujo.' USING ERRCODE='42501';
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.organization_members om
        WHERE om.organization_id=p_organization_id
          AND om.user_id=p_existing_user_id
    ) THEN
        RAISE EXCEPTION 'El usuario ya tiene una membresía en esta organización.';
    END IF;

    SELECT r.slug INTO v_target_role
    FROM public.roles r
    WHERE r.id=p_role_id AND r.organization_id=p_organization_id;
    IF v_target_role IS NULL OR v_target_role NOT IN ('owner','manager','analyst','employee') THEN
        RAISE EXCEPTION 'Rol no válido para esta organización.';
    END IF;
    IF v_actor_role IS DISTINCT FROM 'super_admin' AND v_target_role='owner' THEN
        RAISE EXCEPTION 'Solo Super Admin puede asignar el rol Owner.' USING ERRCODE='42501';
    END IF;

    SELECT coalesce(array_agg(DISTINCT x ORDER BY x),'{}'::bigint[])
      INTO v_branch_ids
      FROM unnest(coalesce(p_branch_ids,'{}'::bigint[])) x;
    SELECT count(*) INTO v_branch_count
    FROM public."Supermarkets" s
    WHERE s.organization_id=p_organization_id
      AND s.is_active IS TRUE
      AND s.id=ANY(v_branch_ids);

    IF v_target_role<>'owner'
       AND (cardinality(v_branch_ids)=0 OR v_branch_count<>cardinality(v_branch_ids)) THEN
        RAISE EXCEPTION 'Asigna al menos una sucursal activa de esta organización.';
    END IF;
    IF v_target_role='owner'
       AND cardinality(v_branch_ids)>0
       AND v_branch_count<>cardinality(v_branch_ids) THEN
        RAISE EXCEPTION 'Una sucursal no pertenece a esta organización o está inactiva.';
    END IF;

    INSERT INTO public.organization_members(organization_id,user_id,role,role_id,is_active)
    VALUES(p_organization_id,p_existing_user_id,v_target_role,p_role_id,true);

    IF cardinality(v_branch_ids)>0 THEN
        INSERT INTO public.user_supermarket_access(user_id,supermarket_id,is_active)
        SELECT p_existing_user_id,x,true FROM unnest(v_branch_ids) x;
    END IF;

    SELECT s.id INTO v_audit_branch
    FROM public."Supermarkets" s
    WHERE s.organization_id=p_organization_id
    ORDER BY s.id LIMIT 1;

    INSERT INTO public.audit_logs(
        supermarket_id,user_id,action,table_name,record_id,old_values,new_values
    )
    VALUES(
        v_audit_branch,p_actor_id,'ATTACH_EXISTING_USER','organization_members',
        p_existing_user_id::text,NULL,
        jsonb_build_object('organization_id',p_organization_id,'role',v_target_role,'branch_ids',v_branch_ids)
    );
END;
$function$;

REVOKE ALL ON FUNCTION private.pri_attach_existing_user_atomic(uuid,bigint,uuid,bigint,bigint[])
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION private.pri_attach_existing_user_atomic(uuid,bigint,uuid,bigint,bigint[])
    TO service_role;

CREATE OR REPLACE FUNCTION public.pri_attach_existing_user_atomic(
    p_actor_id uuid,
    p_organization_id bigint,
    p_existing_user_id uuid,
    p_role_id bigint,
    p_branch_ids bigint[]
)
RETURNS void
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_attach_existing_user_atomic(
        p_actor_id,p_organization_id,p_existing_user_id,p_role_id,p_branch_ids
    );
$function$;

REVOKE ALL ON FUNCTION public.pri_attach_existing_user_atomic(uuid,bigint,uuid,bigint,bigint[])
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_attach_existing_user_atomic(uuid,bigint,uuid,bigint,bigint[])
    TO service_role;

COMMIT;
