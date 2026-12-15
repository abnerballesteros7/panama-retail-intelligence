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

