-- PRI RLS performance hardening.
-- Preserve the existing authorization semantics while reducing repeated policy
-- evaluation and indexing foreign-key columns used by joins and tenant checks.

CREATE INDEX IF NOT EXISTS idx_csv_imports_uploaded_by
    ON public.csv_imports (uploaded_by);

CREATE INDEX IF NOT EXISTS idx_daily_sales_product_id
    ON public.daily_sales (product_id);

CREATE INDEX IF NOT EXISTS idx_inventory_product_id
    ON public.inventory (product_id);

-- Replace three permissive SELECT policies with one equivalent OR policy.
DROP POLICY IF EXISTS profiles_select_org_owner ON public.profiles;
DROP POLICY IF EXISTS profiles_select_own ON public.profiles;
DROP POLICY IF EXISTS profiles_select_super_admin ON public.profiles;

CREATE POLICY profiles_select_authorized
    ON public.profiles
    FOR SELECT
    TO authenticated
    USING (
        (SELECT private.is_super_admin())
        OR id = (SELECT auth.uid())
        OR EXISTS (
            SELECT 1
            FROM public.organization_members om
            WHERE om.user_id = profiles.id
              AND private.can_manage_org(om.organization_id)
        )
    );

-- Cache identity/role helper evaluation once per statement.
DROP POLICY IF EXISTS "Only Super Admin can update PRI AI settings"
    ON public.pri_ai_settings;

CREATE POLICY "Only Super Admin can update PRI AI settings"
    ON public.pri_ai_settings
    FOR UPDATE
    TO authenticated
    USING ((SELECT private.is_super_admin()))
    WITH CHECK (
        (SELECT private.is_super_admin())
        AND updated_by = (SELECT auth.uid())
    );
