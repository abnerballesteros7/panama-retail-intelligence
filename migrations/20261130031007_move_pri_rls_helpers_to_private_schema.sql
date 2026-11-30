-- PRI security hardening: move SECURITY DEFINER RLS helpers out of the exposed public schema.
-- Applied to Supabase project zirernbajgmoqhusnccw on 2026-11-30.
-- RLS policy dependencies remain attached to the same function OIDs after ALTER FUNCTION SET SCHEMA.
-- Keep authenticated USAGE/EXECUTE so policies can evaluate; private must not be added to API exposed schemas.

CREATE SCHEMA IF NOT EXISTS private AUTHORIZATION postgres;
REVOKE ALL ON SCHEMA private FROM PUBLIC, anon;
GRANT USAGE ON SCHEMA private TO authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA private
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

ALTER FUNCTION public.can_access_supermarket(bigint) SET SCHEMA private;
ALTER FUNCTION public.can_manage_org(bigint) SET SCHEMA private;
ALTER FUNCTION public.current_user_role() SET SCHEMA private;
ALTER FUNCTION public.current_user_supermarket_id() SET SCHEMA private;
ALTER FUNCTION public.has_permission(bigint, text) SET SCHEMA private;
ALTER FUNCTION public.is_active_org_member(bigint) SET SCHEMA private;
ALTER FUNCTION public.is_super_admin() SET SCHEMA private;

CREATE OR REPLACE FUNCTION private.can_access_supermarket(p_supermarket_id bigint)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
    SELECT
        private.is_super_admin()
        OR EXISTS (
            SELECT 1
            FROM public.profiles p
            JOIN public.organization_members om
              ON om.user_id = p.id
            JOIN public.roles r
              ON r.id = om.role_id
             AND r.organization_id = om.organization_id
            JOIN public.organizations o
              ON o.id = om.organization_id
            JOIN public."Supermarkets" s
              ON s.organization_id = o.id
            WHERE p.id = (SELECT auth.uid())
              AND p.is_active IS TRUE
              AND om.is_active IS TRUE
              AND o.is_active IS TRUE
              AND s.is_active IS TRUE
              AND s.id = p_supermarket_id
              AND (
                    r.slug = 'owner'
                    OR EXISTS (
                        SELECT 1
                        FROM public.user_supermarket_access usa
                        WHERE usa.user_id = p.id
                          AND usa.supermarket_id = s.id
                          AND usa.is_active IS TRUE
                    )
              )
        );
$function$;

CREATE OR REPLACE FUNCTION private.can_manage_org(p_organization_id bigint)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
    SELECT
        private.is_super_admin()
        OR EXISTS (
            SELECT 1
            FROM public.profiles p
            JOIN public.organization_members om
              ON om.user_id = p.id
            JOIN public.roles r
              ON r.id = om.role_id
             AND r.organization_id = om.organization_id
            JOIN public.organizations o
              ON o.id = om.organization_id
            WHERE p.id = (SELECT auth.uid())
              AND p.is_active IS TRUE
              AND om.organization_id = p_organization_id
              AND om.is_active IS TRUE
              AND r.slug = 'owner'
              AND o.is_active IS TRUE
        );
$function$;

CREATE OR REPLACE FUNCTION private.has_permission(p_supermarket_id bigint, p_permission text)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $function$
    SELECT
        private.is_super_admin()
        OR EXISTS (
            SELECT 1
            FROM public.profiles p
            JOIN public.organization_members om
              ON om.user_id = p.id
            JOIN public.roles r
              ON r.id = om.role_id
             AND r.organization_id = om.organization_id
            JOIN public.organizations o
              ON o.id = om.organization_id
            JOIN public."Supermarkets" s
              ON s.organization_id = o.id
            WHERE p.id = (SELECT auth.uid())
              AND p.is_active IS TRUE
              AND om.is_active IS TRUE
              AND o.is_active IS TRUE
              AND s.is_active IS TRUE
              AND s.id = p_supermarket_id
              AND (
                    r.slug = 'owner'
                    OR EXISTS (
                        SELECT 1
                        FROM public.user_supermarket_access usa
                        WHERE usa.user_id = p.id
                          AND usa.supermarket_id = s.id
                          AND usa.is_active IS TRUE
                    )
              )
              AND EXISTS (
                    SELECT 1
                    FROM public.role_permissions rp
                    JOIN public.permissions perm
                      ON perm.id = rp.permission_id
                    WHERE rp.role_id = r.id
                      AND perm.permission_key = p_permission
              )
        );
$function$;

REVOKE ALL ON FUNCTION private.can_access_supermarket(bigint) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION private.can_manage_org(bigint) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION private.current_user_role() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION private.current_user_supermarket_id() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION private.has_permission(bigint, text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION private.is_active_org_member(bigint) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION private.is_super_admin() FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION private.can_access_supermarket(bigint) TO authenticated;
GRANT EXECUTE ON FUNCTION private.can_manage_org(bigint) TO authenticated;
GRANT EXECUTE ON FUNCTION private.current_user_role() TO authenticated;
GRANT EXECUTE ON FUNCTION private.current_user_supermarket_id() TO authenticated;
GRANT EXECUTE ON FUNCTION private.has_permission(bigint, text) TO authenticated;
GRANT EXECUTE ON FUNCTION private.is_active_org_member(bigint) TO authenticated;
GRANT EXECUTE ON FUNCTION private.is_super_admin() TO authenticated;
