-- Tenant-scoped consent for sending authorized PRI business-data context to Cloudflare Workers AI.
-- This migration only creates the consent record and RLS boundary. It does not
-- approve any organization and does not enable external processing by itself.

CREATE TABLE IF NOT EXISTS public.pri_ai_org_processing_consents (
    organization_id bigint PRIMARY KEY
        REFERENCES public.organizations(id) ON DELETE CASCADE,
    provider text NOT NULL
        CHECK (provider = 'cloudflare_workers_ai'),
    notice_version text NOT NULL
        CHECK (length(btrim(notice_version)) BETWEEN 1 AND 80),
    approved_by uuid NOT NULL
        REFERENCES auth.users(id) ON DELETE RESTRICT,
    approved_at timestamptz NOT NULL DEFAULT now(),
    revoked_by uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
    revoked_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.pri_ai_org_processing_consents ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.pri_ai_org_processing_consents FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON TABLE public.pri_ai_org_processing_consents TO authenticated;

CREATE POLICY pri_ai_org_processing_consents_owner_select
ON public.pri_ai_org_processing_consents
FOR SELECT TO authenticated
USING (
    private.can_manage_org(organization_id)
    OR EXISTS (
        SELECT 1
        FROM public.organization_members om
        WHERE om.organization_id = pri_ai_org_processing_consents.organization_id
          AND om.user_id = (SELECT auth.uid())
          AND om.is_active IS TRUE
    )
);

CREATE POLICY pri_ai_org_processing_consents_owner_insert
ON public.pri_ai_org_processing_consents
FOR INSERT TO authenticated
WITH CHECK (
    EXISTS (
        SELECT 1
        FROM public.organization_members om
        JOIN public.roles r
          ON r.id = om.role_id
         AND r.organization_id = om.organization_id
        JOIN public.organizations o
          ON o.id = om.organization_id
        JOIN public.profiles p
          ON p.id = om.user_id
        WHERE om.organization_id = pri_ai_org_processing_consents.organization_id
          AND om.user_id = (SELECT auth.uid())
          AND om.is_active IS TRUE
          AND r.slug = 'owner'
          AND o.is_active IS TRUE
          AND p.is_active IS TRUE
    )
    AND approved_by = (SELECT auth.uid())
    AND revoked_at IS NULL
);

CREATE POLICY pri_ai_org_processing_consents_owner_update
ON public.pri_ai_org_processing_consents
FOR UPDATE TO authenticated
USING (EXISTS (
        SELECT 1
        FROM public.organization_members om
        JOIN public.roles r
          ON r.id = om.role_id
         AND r.organization_id = om.organization_id
        JOIN public.organizations o
          ON o.id = om.organization_id
        JOIN public.profiles p
          ON p.id = om.user_id
        WHERE om.organization_id = pri_ai_org_processing_consents.organization_id
          AND om.user_id = (SELECT auth.uid())
          AND om.is_active IS TRUE
          AND r.slug = 'owner'
          AND o.is_active IS TRUE
          AND p.is_active IS TRUE
    ))
WITH CHECK (
    EXISTS (
        SELECT 1
        FROM public.organization_members om
        JOIN public.roles r
          ON r.id = om.role_id
         AND r.organization_id = om.organization_id
        JOIN public.organizations o
          ON o.id = om.organization_id
        JOIN public.profiles p
          ON p.id = om.user_id
        WHERE om.organization_id = pri_ai_org_processing_consents.organization_id
          AND om.user_id = (SELECT auth.uid())
          AND om.is_active IS TRUE
          AND r.slug = 'owner'
          AND o.is_active IS TRUE
          AND p.is_active IS TRUE
    )
    AND (
        (approved_by = (SELECT auth.uid()) AND revoked_by IS NULL)
        OR (revoked_by = (SELECT auth.uid()) AND revoked_at IS NOT NULL)
    )
);

COMMENT ON TABLE public.pri_ai_org_processing_consents IS
'Explicit per-organization approval for external PRI AI processing through Cloudflare Workers AI. No row means denied; revocation blocks subsequent external requests.';
