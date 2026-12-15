-- Keep the exposed PostgREST function SECURITY INVOKER.
-- The privileged implementation lives in the non-exposed private schema and
-- retains the active-Owner membership check before creating a free tenant.
GRANT USAGE ON SCHEMA private TO authenticated;

CREATE OR REPLACE FUNCTION private.create_owner_organization(
    p_name text,
    p_slug text,
    p_contact_email text DEFAULT NULL
)
RETURNS TABLE (
    id bigint,
    name text,
    slug text,
    subscription_plan text
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_user_id uuid := (SELECT auth.uid());
    v_organization_id bigint;
    v_owner_role_id bigint;
    v_name text := btrim(COALESCE(p_name, ''));
    v_slug text := lower(btrim(COALESCE(p_slug, '')));
    v_email text := NULLIF(lower(btrim(COALESCE(p_contact_email, ''))), '');
BEGIN
    IF v_user_id IS NULL THEN
        RAISE EXCEPTION 'Se requiere una sesión autenticada.' USING ERRCODE = '42501';
    END IF;
    IF length(v_name) < 2 OR length(v_name) > 120 THEN
        RAISE EXCEPTION 'El nombre debe tener entre 2 y 120 caracteres.' USING ERRCODE = '22023';
    END IF;
    IF v_slug !~ '^[a-z0-9]+(-[a-z0-9]+)*$' OR length(v_slug) > 120 THEN
        RAISE EXCEPTION 'El identificador de organización no es válido.' USING ERRCODE = '22023';
    END IF;
    IF v_email IS NOT NULL AND v_email !~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}$' THEN
        RAISE EXCEPTION 'El correo de contacto no es válido.' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.profiles p
        JOIN public.organization_members om ON om.user_id = p.id
        JOIN public.roles r ON r.id = om.role_id AND r.organization_id = om.organization_id
        JOIN public.organizations o ON o.id = om.organization_id
        WHERE p.id = v_user_id
          AND p.role = 'owner'
          AND p.is_active IS TRUE
          AND om.is_active IS TRUE
          AND r.slug = 'owner'
          AND o.is_active IS TRUE
    ) THEN
        RAISE EXCEPTION 'Solo un Owner activo puede crear otra organización.' USING ERRCODE = '42501';
    END IF;

    INSERT INTO public.organizations (name, slug, contact_email, subscription_plan, is_active)
    VALUES (v_name, v_slug, v_email, 'free', TRUE)
    RETURNING organizations.id INTO v_organization_id;

    SELECT r.id INTO v_owner_role_id
    FROM public.roles r
    WHERE r.organization_id = v_organization_id AND r.slug = 'owner'
    LIMIT 1;
    IF v_owner_role_id IS NULL THEN
        RAISE EXCEPTION 'No se pudo inicializar el rol Owner de la organización.';
    END IF;

    INSERT INTO public.organization_members (organization_id, user_id, role, role_id, is_active)
    VALUES (v_organization_id, v_user_id, 'owner', v_owner_role_id, TRUE);

    RETURN QUERY
    SELECT o.id, o.name, o.slug, o.subscription_plan
    FROM public.organizations o
    WHERE o.id = v_organization_id;
END;
$function$;

REVOKE ALL ON FUNCTION private.create_owner_organization(text, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.create_owner_organization(text, text, text) TO authenticated;

CREATE OR REPLACE FUNCTION public.create_owner_organization(
    p_name text,
    p_slug text,
    p_contact_email text DEFAULT NULL
)
RETURNS TABLE (
    id bigint,
    name text,
    slug text,
    subscription_plan text
)
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $function$
    SELECT * FROM private.create_owner_organization(p_name, p_slug, p_contact_email);
$function$;

REVOKE ALL ON FUNCTION public.create_owner_organization(text, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.create_owner_organization(text, text, text) TO authenticated;

COMMENT ON FUNCTION public.create_owner_organization(text, text, text) IS
'SECURITY INVOKER PostgREST adapter for owner-only organization creation; privileged checks and writes are isolated in private.create_owner_organization.';
