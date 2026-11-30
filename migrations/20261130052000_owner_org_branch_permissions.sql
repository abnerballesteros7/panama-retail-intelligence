-- PRI: enforce organization-scoped permissions for organization and branch management.
-- Owners (and any future role explicitly granted these permissions) may manage only
-- organizations/branches for which they have an active membership and permission.
-- Physical branch deletion remains Super Admin-only; authorized users can deactivate branches.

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
          AND p.role = om.role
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

-- Organization settings: require the organization.manage permission.
DROP POLICY IF EXISTS organizations_update_super_admin
    ON public.organizations;
DROP POLICY IF EXISTS organizations_update_authorized
    ON public.organizations;

CREATE POLICY organizations_update_authorized
    ON public.organizations
    FOR UPDATE
    TO authenticated
    USING (
        private.is_super_admin()
        OR private.has_org_permission(id, 'organization.manage')
    )
    WITH CHECK (
        private.is_super_admin()
        OR private.has_org_permission(id, 'organization.manage')
    );

-- Branch creation and updates: require branches.manage within the parent organization.
DROP POLICY IF EXISTS supermarkets_insert_super_admin
    ON public."Supermarkets";
DROP POLICY IF EXISTS supermarkets_insert_authorized
    ON public."Supermarkets";

CREATE POLICY supermarkets_insert_authorized
    ON public."Supermarkets"
    FOR INSERT
    TO authenticated
    WITH CHECK (
        private.is_super_admin()
        OR private.has_org_permission(organization_id, 'branches.manage')
    );

DROP POLICY IF EXISTS supermarkets_update_super_admin
    ON public."Supermarkets";
DROP POLICY IF EXISTS supermarkets_update_authorized
    ON public."Supermarkets";

CREATE POLICY supermarkets_update_authorized
    ON public."Supermarkets"
    FOR UPDATE
    TO authenticated
    USING (
        private.is_super_admin()
        OR private.has_org_permission(organization_id, 'branches.manage')
    )
    WITH CHECK (
        private.is_super_admin()
        OR private.has_org_permission(organization_id, 'branches.manage')
    );
