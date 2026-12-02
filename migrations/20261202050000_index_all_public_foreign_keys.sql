BEGIN;

-- Cover every public foreign key with a matching leading-column index.
-- These indexes prevent parent-row updates/deletes from requiring broad scans
-- and support tenant-scoped joins. Existing indexes were reviewed for exact
-- column order; indexes with merely overlapping columns do not cover an FK.

CREATE INDEX IF NOT EXISTS branch_operating_calendar_evidence_batch_fk_idx
    ON public.branch_operating_calendar_evidence
       (batch_id, supermarket_id, organization_id, evidence_kind);

CREATE INDEX IF NOT EXISTS branch_product_assortment_evidence_batch_fk_idx
    ON public.branch_product_assortment_evidence
       (batch_id, supermarket_id, organization_id, evidence_kind);
CREATE INDEX IF NOT EXISTS branch_product_assortment_evidence_product_fk_idx
    ON public.branch_product_assortment_evidence (supermarket_id, product_id);

CREATE INDEX IF NOT EXISTS branch_product_availability_evidence_batch_fk_idx
    ON public.branch_product_availability_evidence
       (batch_id, supermarket_id, organization_id, evidence_kind);
CREATE INDEX IF NOT EXISTS branch_product_availability_evidence_product_fk_idx
    ON public.branch_product_availability_evidence (supermarket_id, product_id);

CREATE INDEX IF NOT EXISTS daily_sales_import_observations_created_by_idx
    ON public.daily_sales_import_observations (created_by);
CREATE INDEX IF NOT EXISTS daily_sales_import_observations_import_fk_idx
    ON public.daily_sales_import_observations (import_id, supermarket_id);
CREATE INDEX IF NOT EXISTS daily_sales_import_observations_product_fk_idx
    ON public.daily_sales_import_observations (supermarket_id, product_id);

CREATE INDEX IF NOT EXISTS intelligence_evaluation_artifacts_branch_fk_idx
    ON public.intelligence_evaluation_artifacts (supermarket_id, organization_id);
CREATE INDEX IF NOT EXISTS intelligence_evaluation_artifacts_created_by_idx
    ON public.intelligence_evaluation_artifacts (created_by);

CREATE INDEX IF NOT EXISTS operational_evidence_batches_branch_fk_idx
    ON public.operational_evidence_batches (supermarket_id, organization_id);
CREATE INDEX IF NOT EXISTS operational_evidence_batches_reviewed_by_idx
    ON public.operational_evidence_batches (reviewed_by);
CREATE INDEX IF NOT EXISTS operational_evidence_batches_supersedes_fk_idx
    ON public.operational_evidence_batches
       (supersedes_batch_id, supermarket_id, organization_id, evidence_kind);

CREATE INDEX IF NOT EXISTS operational_evidence_review_events_actor_id_idx
    ON public.operational_evidence_review_events (actor_id);
CREATE INDEX IF NOT EXISTS operational_evidence_review_events_batch_fk_idx
    ON public.operational_evidence_review_events
       (batch_id, supermarket_id, organization_id);

CREATE INDEX IF NOT EXISTS pri_ai_settings_updated_by_idx
    ON public.pri_ai_settings (updated_by);

CREATE INDEX IF NOT EXISTS user_access_requests_requested_role_id_idx
    ON public.user_access_requests (requested_role_id);

COMMIT;
