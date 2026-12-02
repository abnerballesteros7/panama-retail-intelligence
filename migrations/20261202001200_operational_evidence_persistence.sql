-- Stage 7.7: persistent, tenant-scoped operational evidence.
-- This migration is committed for CI review only; it is not applied to any database.

BEGIN;

-- ---------------------------------------------------------------------------
-- Permission catalogue, existing-role backfill, and future default roles.
-- ---------------------------------------------------------------------------

INSERT INTO public.permissions (permission_key, description)
VALUES
    ('operational_evidence.read',
     'Consultar evidencia operativa aprobada y su historial dentro de sucursales autorizadas'),
    ('operational_evidence.submit',
     'Enviar nuevas versiones de evidencia operativa para sucursales autorizadas'),
    ('operational_evidence.review',
     'Aprobar, rechazar o revocar evidencia operativa de otro usuario')
ON CONFLICT (permission_key)
DO UPDATE SET description = EXCLUDED.description;

INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles AS r
JOIN public.permissions AS p
  ON p.permission_key IN (
      'operational_evidence.read',
      'operational_evidence.submit',
      'operational_evidence.review'
  )
WHERE r.is_system IS TRUE
  AND r.slug = 'owner'
ON CONFLICT DO NOTHING;

INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles AS r
JOIN public.permissions AS p
  ON p.permission_key IN (
      'operational_evidence.read',
      'operational_evidence.submit'
  )
WHERE r.is_system IS TRUE
  AND r.slug = 'manager'
ON CONFLICT DO NOTHING;

INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles AS r
JOIN public.permissions AS p
  ON p.permission_key = 'operational_evidence.read'
WHERE r.is_system IS TRUE
  AND r.slug = 'analyst'
ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION public.create_pri_default_roles()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
BEGIN
    INSERT INTO public.roles
        (organization_id, name, slug, description, is_system)
    VALUES
        (NEW.id, 'Owner', 'owner',
         'Administración completa de la organización', TRUE),
        (NEW.id, 'Manager', 'manager',
         'Administración de sucursales autorizadas', TRUE),
        (NEW.id, 'Analyst', 'analyst',
         'Consulta de datos e informes', TRUE),
        (NEW.id, 'Employee', 'employee',
         'Acceso operativo limitado', TRUE)
    ON CONFLICT (organization_id, slug) DO NOTHING;

    -- Manager: existing permissions plus evidence read/submit.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'manager'
      AND p.permission_key IN (
        'products.read', 'products.create',
        'products.update', 'products.delete',
        'sales.read', 'sales.create',
        'sales.update', 'sales.delete',
        'inventory.read', 'inventory.update',
        'prices.read', 'prices.create', 'prices.update',
        'imports.read', 'imports.create',
        'reports.read',
        'operational_evidence.read', 'operational_evidence.submit'
      )
    ON CONFLICT DO NOTHING;

    -- Analyst: existing read permissions plus evidence read.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'analyst'
      AND p.permission_key IN (
        'products.read', 'sales.read',
        'inventory.read', 'prices.read',
        'imports.read', 'reports.read',
        'operational_evidence.read'
      )
    ON CONFLICT DO NOTHING;

    -- Employee: no operational-evidence permissions by default.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'employee'
      AND p.permission_key IN (
        'products.read', 'sales.read', 'inventory.read'
      )
    ON CONFLICT DO NOTHING;

    -- Owner receives every permission present at organization creation.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'owner'
    ON CONFLICT DO NOTHING;

    RETURN NEW;
END;
$$;

-- ---------------------------------------------------------------------------
-- Composite tenant keys. Existing primary keys remain unchanged.
-- ---------------------------------------------------------------------------

ALTER TABLE public."Supermarkets"
    ADD CONSTRAINT supermarkets_id_organization_id_key
    UNIQUE (id, organization_id);

-- ---------------------------------------------------------------------------
-- Immutable evidence batch versions and normalized assertions.
-- ---------------------------------------------------------------------------

CREATE TABLE public.operational_evidence_batches (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    organization_id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    evidence_kind text NOT NULL
        CHECK (evidence_kind IN ('branch_calendar', 'product_assortment')),
    source_category text NOT NULL
        CHECK (length(btrim(source_category)) BETWEEN 1 AND 80),
    source_reference text,
    original_filename text
        CHECK (original_filename IS NULL OR
               (length(original_filename) BETWEEN 1 AND 255
                AND position('/' IN original_filename) = 0
                AND position(chr(92) IN original_filename) = 0)),
    content_sha256 text NOT NULL
        CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    byte_size bigint NOT NULL CHECK (byte_size > 0),
    coverage_start date NOT NULL,
    coverage_end date NOT NULL,
    validator_version text NOT NULL
        CHECK (length(btrim(validator_version)) BETWEEN 1 AND 80),
    validation_status text NOT NULL DEFAULT 'passed'
        CHECK (validation_status = 'passed'),
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected', 'superseded', 'revoked')),
    submitted_by uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
    submitted_at timestamptz NOT NULL DEFAULT now(),
    reviewed_by uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
    reviewed_at timestamptz,
    review_reason text,
    supersedes_batch_id bigint,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT operational_evidence_batches_coverage_check
        CHECK (coverage_end >= coverage_start),
    CONSTRAINT operational_evidence_batches_branch_fk
        FOREIGN KEY (supermarket_id, organization_id)
        REFERENCES public."Supermarkets" (id, organization_id)
        ON DELETE RESTRICT,
    CONSTRAINT operational_evidence_batches_tenant_unique
        UNIQUE (id, supermarket_id, organization_id),
    CONSTRAINT operational_evidence_batches_tenant_kind_unique
        UNIQUE (id, supermarket_id, organization_id, evidence_kind),
    CONSTRAINT operational_evidence_batches_supersedes_fk
        FOREIGN KEY (
            supersedes_batch_id, supermarket_id, organization_id, evidence_kind
        )
        REFERENCES public.operational_evidence_batches (
            id, supermarket_id, organization_id, evidence_kind
        )
        ON DELETE RESTRICT,
    CONSTRAINT operational_evidence_batches_not_self_superseding
        CHECK (supersedes_batch_id IS NULL OR supersedes_batch_id <> id)
);

CREATE INDEX operational_evidence_batches_tenant_status_idx
    ON public.operational_evidence_batches
       (organization_id, supermarket_id, status, evidence_kind, coverage_start, coverage_end);

CREATE INDEX operational_evidence_batches_submitter_idx
    ON public.operational_evidence_batches (submitted_by, submitted_at DESC);

CREATE UNIQUE INDEX operational_evidence_batches_one_successor_idx
    ON public.operational_evidence_batches (supersedes_batch_id)
    WHERE supersedes_batch_id IS NOT NULL;

CREATE TABLE public.branch_operating_calendar_evidence (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    organization_id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    batch_id bigint NOT NULL,
    evidence_kind text NOT NULL DEFAULT 'branch_calendar'
        CHECK (evidence_kind = 'branch_calendar'),
    business_date date NOT NULL,
    operating_status text NOT NULL
        CHECK (operating_status IN ('expected_reporting_day', 'confirmed_closed')),
    source_reference text,
    source_row_number integer CHECK (source_row_number IS NULL OR source_row_number > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT branch_operating_calendar_evidence_batch_fk
        FOREIGN KEY (batch_id, supermarket_id, organization_id, evidence_kind)
        REFERENCES public.operational_evidence_batches
            (id, supermarket_id, organization_id, evidence_kind)
        ON DELETE RESTRICT,
    CONSTRAINT branch_operating_calendar_evidence_date_unique
        UNIQUE (batch_id, business_date)
);

CREATE INDEX branch_operating_calendar_evidence_date_idx
    ON public.branch_operating_calendar_evidence
       (organization_id, supermarket_id, business_date);

CREATE TABLE public.branch_product_assortment_evidence (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    organization_id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    batch_id bigint NOT NULL,
    evidence_kind text NOT NULL DEFAULT 'product_assortment'
        CHECK (evidence_kind = 'product_assortment'),
    product_id bigint NOT NULL,
    assortment_status text NOT NULL
        CHECK (assortment_status IN ('assorted', 'not_assorted')),
    effective_start date NOT NULL,
    effective_end date,
    source_reference text,
    source_row_number integer CHECK (source_row_number IS NULL OR source_row_number > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT branch_product_assortment_evidence_dates_check
        CHECK (effective_end IS NULL OR effective_end >= effective_start),
    CONSTRAINT branch_product_assortment_evidence_batch_fk
        FOREIGN KEY (batch_id, supermarket_id, organization_id, evidence_kind)
        REFERENCES public.operational_evidence_batches
            (id, supermarket_id, organization_id, evidence_kind)
        ON DELETE RESTRICT,
    CONSTRAINT branch_product_assortment_evidence_product_fk
        FOREIGN KEY (supermarket_id, product_id)
        REFERENCES public.products (supermarket_id, id)
        ON DELETE RESTRICT
);

CREATE INDEX branch_product_assortment_evidence_lookup_idx
    ON public.branch_product_assortment_evidence
       (organization_id, supermarket_id, product_id, effective_start, effective_end);

CREATE INDEX branch_product_assortment_evidence_batch_idx
    ON public.branch_product_assortment_evidence (batch_id, product_id);

CREATE TABLE public.operational_evidence_review_events (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    organization_id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    batch_id bigint NOT NULL,
    event_type text NOT NULL
        CHECK (event_type IN ('submitted', 'approved', 'rejected', 'revoked', 'superseded')),
    actor_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    reason text,
    batch_sha256 text NOT NULL CHECK (batch_sha256 ~ '^[0-9a-f]{64}$'),
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(metadata) = 'object'),
    CONSTRAINT operational_evidence_review_events_batch_fk
        FOREIGN KEY (batch_id, supermarket_id, organization_id)
        REFERENCES public.operational_evidence_batches
            (id, supermarket_id, organization_id)
        ON DELETE RESTRICT,
    CONSTRAINT operational_evidence_review_events_reason_check
        CHECK (
            event_type NOT IN ('approved', 'rejected', 'revoked')
            OR length(btrim(COALESCE(reason, ''))) > 0
        )
);

CREATE INDEX operational_evidence_review_events_batch_idx
    ON public.operational_evidence_review_events (batch_id, occurred_at, id);

-- ---------------------------------------------------------------------------
-- Server-derived submitter and branch/permission validation.
-- ---------------------------------------------------------------------------

CREATE FUNCTION private.prepare_operational_evidence_batch()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
DECLARE
    v_actor uuid := (SELECT auth.uid());
BEGIN
    IF v_actor IS NULL OR private.is_super_admin() THEN
        RAISE EXCEPTION 'Authenticated tenant submitter required'
            USING ERRCODE = '42501';
    END IF;

    IF NEW.submitted_by IS NOT NULL AND NEW.submitted_by <> v_actor THEN
        RAISE EXCEPTION 'Submitter identity must match auth.uid()'
            USING ERRCODE = '42501';
    END IF;

    IF NOT private.can_access_supermarket(NEW.supermarket_id)
       OR NOT private.has_permission(
           NEW.supermarket_id, 'operational_evidence.submit'
       ) THEN
        RAISE EXCEPTION 'Not authorized to submit evidence for this branch'
            USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public."Supermarkets" s
        WHERE s.id = NEW.supermarket_id
          AND s.organization_id = NEW.organization_id
          AND s.is_active IS TRUE
    ) THEN
        RAISE EXCEPTION 'Branch does not belong to the selected organization or is inactive'
            USING ERRCODE = '23514';
    END IF;

    IF NEW.status <> 'pending'
       OR NEW.validation_status <> 'passed'
       OR NEW.reviewed_by IS NOT NULL
       OR NEW.reviewed_at IS NOT NULL
       OR NEW.review_reason IS NOT NULL THEN
        RAISE EXCEPTION 'New evidence batches must start pending and unreviewed'
            USING ERRCODE = '23514';
    END IF;

    NEW.submitted_by := v_actor;
    NEW.submitted_at := now();
    NEW.created_at := now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_prepare_operational_evidence_batch
BEFORE INSERT ON public.operational_evidence_batches
FOR EACH ROW
EXECUTE FUNCTION private.prepare_operational_evidence_batch();

-- Every newly submitted batch gets a server-authored append-only event.
CREATE FUNCTION private.record_operational_evidence_submission()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
BEGIN
    INSERT INTO public.operational_evidence_review_events (
        organization_id, supermarket_id, batch_id,
        event_type, actor_id, reason, batch_sha256, metadata
    )
    VALUES (
        NEW.organization_id, NEW.supermarket_id, NEW.id,
        'submitted', NEW.submitted_by, NULL, NEW.content_sha256,
        jsonb_build_object(
            'evidence_kind', NEW.evidence_kind,
            'validator_version', NEW.validator_version
        )
    );
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_record_operational_evidence_submission
AFTER INSERT ON public.operational_evidence_batches
FOR EACH ROW
EXECUTE FUNCTION private.record_operational_evidence_submission();

-- ---------------------------------------------------------------------------
-- Append-only review events drive the only permitted state transitions.
-- ---------------------------------------------------------------------------

CREATE FUNCTION private.apply_operational_evidence_review_event()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
DECLARE
    v_actor uuid := (SELECT auth.uid());
    v_batch public.operational_evidence_batches%ROWTYPE;
    v_next_status text;
BEGIN
    IF v_actor IS NULL OR v_actor <> NEW.actor_id THEN
        RAISE EXCEPTION 'Review actor must match auth.uid()'
            USING ERRCODE = '42501';
    END IF;

    IF private.is_super_admin()
       OR NOT private.can_access_supermarket(NEW.supermarket_id)
       OR NOT private.has_permission(
           NEW.supermarket_id, 'operational_evidence.review'
       ) THEN
        RAISE EXCEPTION 'Not authorized for tenant evidence review'
            USING ERRCODE = '42501';
    END IF;

    SELECT *
      INTO v_batch
      FROM public.operational_evidence_batches b
     WHERE b.id = NEW.batch_id
       AND b.supermarket_id = NEW.supermarket_id
       AND b.organization_id = NEW.organization_id
     FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Evidence batch not found'
            USING ERRCODE = '23503';
    END IF;

    IF v_batch.submitted_by = v_actor THEN
        RAISE EXCEPTION 'Evidence submitters cannot review their own batches'
            USING ERRCODE = '42501';
    END IF;

    IF NEW.batch_sha256 <> v_batch.content_sha256 THEN
        RAISE EXCEPTION 'Review event digest does not match immutable batch'
            USING ERRCODE = '23514';
    END IF;

    IF NEW.event_type IN ('approved', 'rejected') THEN
        IF v_batch.status <> 'pending' THEN
            RAISE EXCEPTION 'Only pending evidence can be approved or rejected'
                USING ERRCODE = '23514';
        END IF;
        v_next_status := NEW.event_type;
    ELSIF NEW.event_type = 'revoked' THEN
        IF v_batch.status <> 'approved' THEN
            RAISE EXCEPTION 'Only approved evidence can be revoked'
                USING ERRCODE = '23514';
        END IF;
        v_next_status := 'revoked';
    ELSE
        RAISE EXCEPTION 'Unsupported tenant review event type'
            USING ERRCODE = '23514';
    END IF;

    IF length(btrim(COALESCE(NEW.reason, ''))) = 0 THEN
        RAISE EXCEPTION 'A nonblank review reason is required'
            USING ERRCODE = '23514';
    END IF;

    NEW.actor_id := v_actor;
    NEW.occurred_at := now();

    UPDATE public.operational_evidence_batches
       SET status = v_next_status,
           reviewed_by = v_actor,
           reviewed_at = now(),
           review_reason = NEW.reason
     WHERE id = v_batch.id;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_apply_operational_evidence_review_event
BEFORE INSERT ON public.operational_evidence_review_events
FOR EACH ROW
WHEN (NEW.event_type IN ('approved', 'rejected', 'revoked'))
EXECUTE FUNCTION private.apply_operational_evidence_review_event();

-- ---------------------------------------------------------------------------
-- Prevent overlapping assortment intervals within one immutable batch.
-- Intervals are inclusive; NULL effective_end means open-ended.
-- ---------------------------------------------------------------------------

CREATE FUNCTION private.prevent_operational_assortment_overlap()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM public.branch_product_assortment_evidence existing
        WHERE existing.batch_id = NEW.batch_id
          AND existing.product_id = NEW.product_id
          AND existing.id <> COALESCE(NEW.id, -1)
          AND daterange(
              existing.effective_start,
              CASE WHEN existing.effective_end IS NULL
                   THEN NULL ELSE existing.effective_end + 1 END,
              '[)'
          ) && daterange(
              NEW.effective_start,
              CASE WHEN NEW.effective_end IS NULL
                   THEN NULL ELSE NEW.effective_end + 1 END,
              '[)'
          )
    ) THEN
        RAISE EXCEPTION 'Overlapping assortment intervals for the same product and batch'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_prevent_operational_assortment_overlap
BEFORE INSERT OR UPDATE ON public.branch_product_assortment_evidence
FOR EACH ROW
EXECUTE FUNCTION private.prevent_operational_assortment_overlap();

-- SECURITY DEFINER lookup keeps child INSERT policies independent of batch
-- SELECT grants, without querying organization_members from an RLS policy.
CREATE FUNCTION private.can_append_operational_evidence_child(
    p_batch_id bigint,
    p_supermarket_id bigint,
    p_organization_id bigint,
    p_evidence_kind text
)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path TO ''
AS $$
    SELECT
        NOT private.is_super_admin()
        AND private.can_access_supermarket(p_supermarket_id)
        AND private.has_permission(
            p_supermarket_id, 'operational_evidence.submit'
        )
        AND EXISTS (
            SELECT 1
            FROM public.operational_evidence_batches b
            WHERE b.id = p_batch_id
              AND b.supermarket_id = p_supermarket_id
              AND b.organization_id = p_organization_id
              AND b.evidence_kind = p_evidence_kind
              AND b.status = 'pending'
              AND b.submitted_by = (SELECT auth.uid())
        );
$$;

-- A correction is a new immutable version. The prior approval remains in the
-- event history, while the previous version becomes non-consumable.
CREATE FUNCTION private.supersede_operational_evidence_batch()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $supersede$
DECLARE
    v_previous public.operational_evidence_batches%ROWTYPE;
BEGIN
    IF NEW.supersedes_batch_id IS NULL THEN
        RETURN NEW;
    END IF;

    SELECT *
      INTO v_previous
      FROM public.operational_evidence_batches b
     WHERE b.id = NEW.supersedes_batch_id
       AND b.supermarket_id = NEW.supermarket_id
       AND b.organization_id = NEW.organization_id
       AND b.evidence_kind = NEW.evidence_kind
     FOR UPDATE;

    IF NOT FOUND OR v_previous.status <> 'approved' THEN
        RAISE EXCEPTION 'Only an approved batch in the same tenant and evidence stream can be corrected'
            USING ERRCODE = '23514';
    END IF;

    UPDATE public.operational_evidence_batches
       SET status = 'superseded'
     WHERE id = v_previous.id;

    INSERT INTO public.operational_evidence_review_events (
        organization_id, supermarket_id, batch_id,
        event_type, actor_id, reason, batch_sha256, metadata
    )
    VALUES (
        v_previous.organization_id, v_previous.supermarket_id, v_previous.id,
        'superseded', NEW.submitted_by,
        'Superseded by corrected evidence batch ' || NEW.id,
        v_previous.content_sha256,
        jsonb_build_object('superseded_by_batch_id', NEW.id)
    );

    RETURN NEW;
END;
$supersede$;

CREATE TRIGGER trg_supersede_operational_evidence_batch
AFTER INSERT ON public.operational_evidence_batches
FOR EACH ROW
WHEN (NEW.supersedes_batch_id IS NOT NULL)
EXECUTE FUNCTION private.supersede_operational_evidence_batch();

-- ---------------------------------------------------------------------------
-- RLS: no recursive organization_members policies; use existing private
-- SECURITY DEFINER authorization helpers with explicit tenant/branch scope.
-- ---------------------------------------------------------------------------

ALTER TABLE public.operational_evidence_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.branch_operating_calendar_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.branch_product_assortment_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.operational_evidence_review_events ENABLE ROW LEVEL SECURITY;

CREATE POLICY operational_evidence_batches_select_authorized
ON public.operational_evidence_batches
FOR SELECT TO authenticated
USING (
    NOT private.is_super_admin()
    AND
    private.can_access_supermarket(supermarket_id)
    AND private.has_permission(supermarket_id, 'operational_evidence.read')
);

CREATE POLICY operational_evidence_batches_insert_authorized
ON public.operational_evidence_batches
FOR INSERT TO authenticated
WITH CHECK (
    NOT private.is_super_admin()
    AND private.can_access_supermarket(supermarket_id)
    AND private.has_permission(supermarket_id, 'operational_evidence.submit')
    AND submitted_by = (SELECT auth.uid())
    AND status = 'pending'
);

CREATE POLICY branch_operating_calendar_evidence_select_authorized
ON public.branch_operating_calendar_evidence
FOR SELECT TO authenticated
USING (
    NOT private.is_super_admin()
    AND
    private.can_access_supermarket(supermarket_id)
    AND private.has_permission(supermarket_id, 'operational_evidence.read')
);

CREATE POLICY branch_operating_calendar_evidence_insert_authorized
ON public.branch_operating_calendar_evidence
FOR INSERT TO authenticated
WITH CHECK (
    private.can_access_supermarket(supermarket_id)
    AND private.has_permission(supermarket_id, 'operational_evidence.submit')
    AND private.can_append_operational_evidence_child(
        batch_id, supermarket_id, organization_id, 'branch_calendar'
    )
);

CREATE POLICY branch_product_assortment_evidence_select_authorized
ON public.branch_product_assortment_evidence
FOR SELECT TO authenticated
USING (
    NOT private.is_super_admin()
    AND
    private.can_access_supermarket(supermarket_id)
    AND private.has_permission(supermarket_id, 'operational_evidence.read')
);

CREATE POLICY branch_product_assortment_evidence_insert_authorized
ON public.branch_product_assortment_evidence
FOR INSERT TO authenticated
WITH CHECK (
    private.can_access_supermarket(supermarket_id)
    AND private.has_permission(supermarket_id, 'operational_evidence.submit')
    AND private.can_append_operational_evidence_child(
        batch_id, supermarket_id, organization_id, 'product_assortment'
    )
);

CREATE POLICY operational_evidence_review_events_select_authorized
ON public.operational_evidence_review_events
FOR SELECT TO authenticated
USING (
    NOT private.is_super_admin()
    AND
    private.can_access_supermarket(supermarket_id)
    AND private.has_permission(supermarket_id, 'operational_evidence.read')
);

CREATE POLICY operational_evidence_review_events_insert_authorized
ON public.operational_evidence_review_events
FOR INSERT TO authenticated
WITH CHECK (
    event_type IN ('approved', 'rejected', 'revoked')
    AND private.can_access_supermarket(supermarket_id)
    AND private.has_permission(supermarket_id, 'operational_evidence.review')
    AND actor_id = (SELECT auth.uid())
);

-- Explicit grants: default table privileges are intentionally hardened.
GRANT SELECT, INSERT ON public.operational_evidence_batches TO authenticated;
GRANT SELECT, INSERT ON public.branch_operating_calendar_evidence TO authenticated;
GRANT SELECT, INSERT ON public.branch_product_assortment_evidence TO authenticated;
GRANT SELECT, INSERT ON public.operational_evidence_review_events TO authenticated;

GRANT USAGE, SELECT ON SEQUENCE
    public.operational_evidence_batches_id_seq,
    public.branch_operating_calendar_evidence_id_seq,
    public.branch_product_assortment_evidence_id_seq,
    public.operational_evidence_review_events_id_seq
TO authenticated;

REVOKE ALL ON FUNCTION private.prepare_operational_evidence_batch() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION private.record_operational_evidence_submission() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION private.apply_operational_evidence_review_event() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION private.prevent_operational_assortment_overlap() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION private.can_append_operational_evidence_child(bigint, bigint, bigint, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.can_append_operational_evidence_child(bigint, bigint, bigint, text) TO authenticated;
REVOKE ALL ON FUNCTION private.supersede_operational_evidence_batch() FROM PUBLIC, anon, authenticated;

COMMIT;
