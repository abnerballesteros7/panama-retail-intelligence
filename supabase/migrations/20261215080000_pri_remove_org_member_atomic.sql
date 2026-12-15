BEGIN;

CREATE OR REPLACE FUNCTION private.pri_remove_org_member_atomic(
    p_actor_id uuid,
    p_organization_id bigint,
    p_membership_id bigint
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_target_user_id uuid;
    v_target_role text;
    v_target_active boolean;
    v_actor_role text;
    v_active_owner_count bigint;
    v_audit_branch_id bigint;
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

    SELECT om.user_id,om.role,om.is_active
      INTO v_target_user_id,v_target_role,v_target_active
      FROM public.organization_members om
     WHERE om.id=p_membership_id
       AND om.organization_id=p_organization_id
     FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Membresía inexistente.';
    END IF;
    IF v_target_user_id=p_actor_id THEN
        RAISE EXCEPTION 'No puedes retirar tu propia membresía.' USING ERRCODE='42501';
    END IF;
    IF v_target_role='owner' AND v_actor_role IS DISTINCT FROM 'super_admin' THEN
        RAISE EXCEPTION 'Solo Super Admin puede retirar una membresía Owner.' USING ERRCODE='42501';
    END IF;

    IF v_target_role='owner' AND v_target_active IS TRUE THEN
        SELECT count(*) INTO v_active_owner_count
        FROM public.organization_members om
        JOIN public.roles r
          ON r.id=om.role_id AND r.organization_id=om.organization_id
        JOIN public.profiles p
          ON p.id=om.user_id AND p.is_active IS TRUE
        WHERE om.organization_id=p_organization_id
          AND om.role='owner'
          AND r.slug='owner'
          AND om.is_active IS TRUE
          AND om.id<>p_membership_id;
        IF v_active_owner_count < 1 THEN
            RAISE EXCEPTION 'No puedes retirar al último Owner activo de la organización.';
        END IF;
    END IF;

    SELECT s.id INTO v_audit_branch_id
    FROM public."Supermarkets" s
    WHERE s.organization_id=p_organization_id
    ORDER BY s.id
    LIMIT 1;

    DELETE FROM public.user_supermarket_access usa
    USING public."Supermarkets" s
    WHERE usa.supermarket_id=s.id
      AND s.organization_id=p_organization_id
      AND usa.user_id=v_target_user_id;

    DELETE FROM public.organization_members om
    WHERE om.id=p_membership_id
      AND om.organization_id=p_organization_id;

    INSERT INTO public.audit_logs(
        supermarket_id,user_id,action,table_name,record_id,old_values,new_values
    )
    VALUES(
        v_audit_branch_id,p_actor_id,'REMOVE','organization_members',
        v_target_user_id::text,
        jsonb_build_object('organization_id',p_organization_id,'role',v_target_role,'is_active',v_target_active),
        jsonb_build_object('membership_removed',true,'profile_and_auth_preserved',true)
    );
END;
$function$;

REVOKE ALL ON FUNCTION private.pri_remove_org_member_atomic(uuid,bigint,bigint)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION private.pri_remove_org_member_atomic(uuid,bigint,bigint)
    TO service_role;

CREATE OR REPLACE FUNCTION public.pri_remove_org_member_atomic(
    p_actor_id uuid,
    p_organization_id bigint,
    p_membership_id bigint
)
RETURNS void
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT private.pri_remove_org_member_atomic(
        p_actor_id,p_organization_id,p_membership_id
    );
$function$;

REVOKE ALL ON FUNCTION public.pri_remove_org_member_atomic(uuid,bigint,bigint)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.pri_remove_org_member_atomic(uuid,bigint,bigint)
    TO service_role;

COMMENT ON FUNCTION public.pri_remove_org_member_atomic(uuid,bigint,bigint) IS
'Removes only one organization membership and its branch assignments. Preserves the global profile and Auth user; protects self-removal and the last active Owner.';

COMMIT;
