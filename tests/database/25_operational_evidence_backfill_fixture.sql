-- Existing-organization fixture created before the operational-evidence
-- migration so pgTAP can verify the migration's permission backfill.
INSERT INTO public.organizations (
    id, name, slug, is_active, subscription_plan
)
VALUES (
    949999, 'Evidence Backfill Fixture', 'evidence-backfill-fixture', true, 'free'
);
