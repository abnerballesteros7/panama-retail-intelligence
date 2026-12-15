-- Restore tenant-scoped role identity after global profile.role was separated.
-- A profile may be Owner in one organization and Analyst in another.
CREATE OR REPLACE FUNCTION private.has_org_permission(
    p_organization_id bigint,
    p_permission text
)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
    SELECT EXISTS (
        SELECT 1
        FROM public.profiles p
        JOIN public.organization_members om
          ON om.user_id = p.id
        JOIN public.roles r
          ON r.id = om.role_id
         AND r.organization_id = om.organization_id
        JOIN public.organizations o
          ON o.id = om.organization_id
        JOIN public.role_permissions rp
          ON rp.role_id = r.id
        JOIN public.permissions perm
          ON perm.id = rp.permission_id
        WHERE p.id = (SELECT auth.uid())
          AND p.is_active IS TRUE
          AND om.organization_id = p_organization_id
          AND om.is_active IS TRUE
          AND o.is_active IS TRUE
          AND perm.permission_key = p_permission
    );
$function$;

REVOKE ALL ON FUNCTION private.has_org_permission(bigint, text)
    FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.has_org_permission(bigint, text)
    TO authenticated;

COMMENT ON FUNCTION private.has_org_permission(bigint, text) IS
    'Checks permissions through the active organization membership role; profiles.role is reserved for platform identity and is not compared to tenant role.';

-- Subscription plan is platform-controlled. RLS is row-scoped and cannot
-- protect an individual column, so reject tenant-side changes at the database.
CREATE OR REPLACE FUNCTION private.pri_guard_organization_billing_fields()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
BEGIN
    IF NOT private.is_super_admin()
       AND NEW.subscription_plan IS DISTINCT FROM OLD.subscription_plan THEN
        RAISE EXCEPTION 'Solo Super Admin puede modificar el plan de suscripción.'
            USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$function$;

REVOKE ALL ON FUNCTION private.pri_guard_organization_billing_fields()
    FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS pri_guard_organization_billing_fields
    ON public.organizations;
CREATE TRIGGER pri_guard_organization_billing_fields
    BEFORE UPDATE OF subscription_plan ON public.organizations
    FOR EACH ROW
    EXECUTE FUNCTION private.pri_guard_organization_billing_fields();



-- FoodTrace must also authorize against the tenant membership role, not the
-- user's global platform profile role.
CREATE OR REPLACE FUNCTION private.foodtrace_can_access(
    p_organization_id bigint,
    p_branch_id bigint DEFAULT NULL,
    p_write boolean DEFAULT false
)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
    SELECT
        auth.uid() IS NOT NULL
        AND private.organization_has_module(p_organization_id, 'foodtrace')
        AND EXISTS (
            SELECT 1
            FROM public.organizations o
            WHERE o.id = p_organization_id
              AND o.is_active IS TRUE
        )
        AND (
            p_branch_id IS NULL
            OR (
                EXISTS (
                    SELECT 1
                    FROM public."Supermarkets" s
                    WHERE s.id = p_branch_id
                      AND s.organization_id = p_organization_id
                      AND s.is_active IS TRUE
                )
                AND private.can_access_supermarket(p_branch_id)
            )
        )
        AND (
            private.is_super_admin()
            OR EXISTS (
                SELECT 1
                FROM public.organization_members om
                JOIN public.profiles p
                  ON p.id = om.user_id
                JOIN public.roles r
                  ON r.id = om.role_id
                 AND r.organization_id = om.organization_id
                WHERE om.organization_id = p_organization_id
                  AND om.user_id = (SELECT auth.uid())
                  AND om.is_active IS TRUE
                  AND p.is_active IS TRUE
                  AND (NOT p_write OR r.slug IN ('owner','manager'))
            )
        );
$function$;

REVOKE ALL ON FUNCTION private.foodtrace_can_access(bigint,bigint,boolean)
    FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.foodtrace_can_access(bigint,bigint,boolean)
    TO authenticated;

-- Owner self-service organization creation must identify Owner from the
-- membership row, since profiles.role is reserved for platform Super Admin.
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
        RAISE EXCEPTION 'Se requiere una sesión autenticada.'
            USING ERRCODE = '42501';
    END IF;
    IF length(v_name) < 2 OR length(v_name) > 120 THEN
        RAISE EXCEPTION 'El nombre debe tener entre 2 y 120 caracteres.'
            USING ERRCODE = '22023';
    END IF;
    IF v_slug !~ '^[a-z0-9]+(-[a-z0-9]+)*$' OR length(v_slug) > 120 THEN
        RAISE EXCEPTION 'El identificador de organización no es válido.'
            USING ERRCODE = '22023';
    END IF;
    IF v_email IS NOT NULL AND v_email !~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+[.][A-Z]{2,}$' THEN
        RAISE EXCEPTION 'El correo de contacto no es válido.'
            USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.profiles p
        JOIN public.organization_members om
          ON om.user_id = p.id
        JOIN public.roles r
          ON r.id = om.role_id
         AND r.organization_id = om.organization_id
        JOIN public.organizations o
          ON o.id = om.organization_id
        WHERE p.id = v_user_id
          AND p.is_active IS TRUE
          AND om.is_active IS TRUE
          AND om.role = 'owner'
          AND r.slug = 'owner'
          AND o.is_active IS TRUE
    ) THEN
        RAISE EXCEPTION 'Solo un Owner activo puede crear otra organización.'
            USING ERRCODE = '42501';
    END IF;

    INSERT INTO public.organizations (name, slug, contact_email, subscription_plan, is_active)
    VALUES (v_name, v_slug, v_email, 'free', TRUE)
    RETURNING organizations.id INTO v_organization_id;

    SELECT r.id INTO v_owner_role_id
    FROM public.roles r
    WHERE r.organization_id = v_organization_id
      AND r.slug = 'owner'
    LIMIT 1;
    IF v_owner_role_id IS NULL THEN
        RAISE EXCEPTION 'No se pudo inicializar el rol Owner de la organización.';
    END IF;

    INSERT INTO public.organization_members
        (organization_id, user_id, role, role_id, is_active)
    VALUES
        (v_organization_id, v_user_id, 'owner', v_owner_role_id, TRUE);

    RETURN QUERY
    SELECT o.id, o.name, o.slug, o.subscription_plan
    FROM public.organizations o
    WHERE o.id = v_organization_id;
END;
$function$;

REVOKE ALL ON FUNCTION public.create_owner_organization(text,text,text)
    FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.create_owner_organization(text,text,text)
    TO authenticated;

