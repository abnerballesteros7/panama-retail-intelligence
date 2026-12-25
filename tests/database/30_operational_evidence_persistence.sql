BEGIN;

SELECT plan(29);

-- Isolated tenants, identities, roles, branches and products.
INSERT INTO auth.users (id, email)
VALUES
    ('95000000-0000-0000-0000-000000000001', 'evidence.owner.a@example.test'),
    ('95000000-0000-0000-0000-000000000002', 'evidence.manager.a@example.test'),
    ('95000000-0000-0000-0000-000000000003', 'evidence.analyst.a@example.test'),
    ('95000000-0000-0000-0000-000000000004', 'evidence.employee.a@example.test'),
    ('95000000-0000-0000-0000-000000000005', 'evidence.owner.b@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (950001, 'Evidence Tenant A', 'evidence-tenant-a', true, 'free'),
    (950002, 'Evidence Tenant B', 'evidence-tenant-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('95000000-0000-0000-0000-000000000001', 'Evidence Owner A', 'owner', true),
    ('95000000-0000-0000-0000-000000000002', 'Evidence Manager A', 'manager', true),
    ('95000000-0000-0000-0000-000000000003', 'Evidence Analyst A', 'analyst', true),
    ('95000000-0000-0000-0000-000000000004', 'Evidence Employee A', 'employee', true),
    ('95000000-0000-0000-0000-000000000005', 'Evidence Owner B', 'owner', true)
ON CONFLICT (id) DO UPDATE
SET full_name = EXCLUDED.full_name,
    role = EXCLUDED.role,
    is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 950001, u.user_id, r.id, true
FROM (
    VALUES
      ('95000000-0000-0000-0000-000000000001'::uuid, 'owner'::text),
      ('95000000-0000-0000-0000-000000000002'::uuid, 'manager'::text),
      ('95000000-0000-0000-0000-000000000003'::uuid, 'analyst'::text),
      ('95000000-0000-0000-0000-000000000004'::uuid, 'employee'::text)
) AS u(user_id, role_slug)
JOIN public.roles r
  ON r.organization_id = 950001
 AND r.slug = u.role_slug;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 950002, '95000000-0000-0000-0000-000000000005'::uuid, r.id, true
FROM public.roles r
WHERE r.organization_id = 950002
  AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (950001, 950001, 'Evidence Branch A', 'evidence-branch-a', true),
    (950002, 950002, 'Evidence Branch B', 'evidence-branch-b', true);

INSERT INTO public.user_supermarket_access (user_id, supermarket_id, is_active)
VALUES
    ('95000000-0000-0000-0000-000000000002', 950001, true),
    ('95000000-0000-0000-0000-000000000003', 950001, true),
    ('95000000-0000-0000-0000-000000000004', 950001, true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES
    (950101, 950001, 'EVID-A-001', 'Evidence Product A', true),
    (950102, 950002, 'EVID-B-001', 'Evidence Product B', true);

-- The migration also backfills roles that existed before it was applied.
SELECT is(
    (SELECT count(*)
       FROM public.role_permissions rp
       JOIN public.roles r ON r.id = rp.role_id
       JOIN public.permissions p ON p.id = rp.permission_id
      WHERE r.organization_id = 949999
        AND r.slug = 'owner'
        AND p.permission_key LIKE 'operational_evidence.%'),
    3::bigint,
    'Existing Owner role receives all three evidence permissions through backfill'
);

SELECT is(
    (SELECT count(*)
       FROM public.role_permissions rp
       JOIN public.roles r ON r.id = rp.role_id
       JOIN public.permissions p ON p.id = rp.permission_id
      WHERE r.organization_id = 949999
        AND r.slug = 'manager'
        AND p.permission_key LIKE 'operational_evidence.%'),
    2::bigint,
    'Existing Manager role receives read and submit through backfill'
);

SELECT is(
    (SELECT count(*)
       FROM public.role_permissions rp
       JOIN public.roles r ON r.id = rp.role_id
       JOIN public.permissions p ON p.id = rp.permission_id
      WHERE r.organization_id = 949999
        AND r.slug = 'analyst'
        AND p.permission_key LIKE 'operational_evidence.%'),
    1::bigint,
    'Existing Analyst role receives read through backfill'
);

SELECT is(
    (SELECT count(*)
       FROM public.role_permissions rp
       JOIN public.roles r ON r.id = rp.role_id
       JOIN public.permissions p ON p.id = rp.permission_id
      WHERE r.organization_id = 949999
        AND r.slug = 'employee'
        AND p.permission_key LIKE 'operational_evidence.%'),
    0::bigint,
    'Existing Employee role receives no evidence permission through backfill'
);

-- New organizations receive the exact approved default permission matrix.
SELECT is(
    (SELECT count(*)
       FROM public.role_permissions rp
       JOIN public.roles r ON r.id = rp.role_id
       JOIN public.permissions p ON p.id = rp.permission_id
      WHERE r.organization_id = 950001
        AND r.slug = 'owner'
        AND p.permission_key LIKE 'operational_evidence.%'),
    3::bigint,
    'Owner receives read, submit and review by default'
);

SELECT is(
    (SELECT count(*)
       FROM public.role_permissions rp
       JOIN public.roles r ON r.id = rp.role_id
       JOIN public.permissions p ON p.id = rp.permission_id
      WHERE r.organization_id = 950001
        AND r.slug = 'manager'
        AND p.permission_key LIKE 'operational_evidence.%'),
    2::bigint,
    'Manager receives read and submit but not review'
);

SELECT is(
    (SELECT count(*)
       FROM public.role_permissions rp
       JOIN public.roles r ON r.id = rp.role_id
       JOIN public.permissions p ON p.id = rp.permission_id
      WHERE r.organization_id = 950001
        AND r.slug = 'analyst'
        AND p.permission_key LIKE 'operational_evidence.%'),
    1::bigint,
    'Analyst receives read only'
);

SELECT is(
    (SELECT count(*)
       FROM public.role_permissions rp
       JOIN public.roles r ON r.id = rp.role_id
       JOIN public.permissions p ON p.id = rp.permission_id
      WHERE r.organization_id = 950001
        AND r.slug = 'employee'
        AND p.permission_key LIKE 'operational_evidence.%'),
    0::bigint,
    'Employee receives no operational-evidence permission by default'
);

SELECT is(
    (SELECT count(*) FROM public.permissions
      WHERE permission_key IN (
        'operational_evidence.read',
        'operational_evidence.submit',
        'operational_evidence.review'
      )),
    3::bigint,
    'The three operational-evidence permission keys exist exactly once'
);

-- Owner A submits. The database derives submitter identity and records an event.
SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '95000000-0000-0000-0000-000000000001',
    true
);

SELECT lives_ok(
    $$INSERT INTO public.operational_evidence_batches (
        organization_id, supermarket_id, evidence_kind, source_category,
        source_reference, original_filename, content_sha256, byte_size,
        coverage_start, coverage_end, validator_version, submitted_by
    ) VALUES (
        950001, 950001, 'branch_calendar', 'branch_manager_attestation',
        'weekly-calendar-2026-12', 'calendar.csv', repeat('a', 64), 128,
        DATE '2026-12-01', DATE '2026-12-31', 'pri-csv-validator-1',
        auth.uid()
    )$$,
    'Owner can submit evidence for an authorized branch'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_review_events
      WHERE batch_sha256 = repeat('a', 64)
        AND event_type = 'submitted'
        AND actor_id = auth.uid()),
    1::bigint,
    'Submission automatically records a server-authored event'
);

SELECT throws_ok(
    $$INSERT INTO public.operational_evidence_review_events (
        organization_id, supermarket_id, batch_id, event_type,
        actor_id, reason, batch_sha256
    )
    SELECT organization_id, supermarket_id, id, 'approved',
           auth.uid(), 'Self approval attempt', content_sha256
      FROM public.operational_evidence_batches
     WHERE content_sha256 = repeat('a', 64)$$,
    '42501',
    NULL,
    'An Owner cannot approve their own submitted batch'
);

SELECT is(
    (SELECT status FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('a', 64)),
    'pending',
    'A self-approval attempt leaves the batch pending'
);

-- Manager submits a second batch and its normalized calendar assertion.
SELECT set_config(
    'request.jwt.claim.sub',
    '95000000-0000-0000-0000-000000000002',
    true
);

SELECT lives_ok(
    $$INSERT INTO public.operational_evidence_batches (
        organization_id, supermarket_id, evidence_kind, source_category,
        content_sha256, byte_size, coverage_start, coverage_end,
        validator_version, submitted_by
    ) VALUES (
        950001, 950001, 'branch_calendar', 'branch_manager_attestation',
        repeat('b', 64), 96, DATE '2026-12-01', DATE '2026-12-31',
        'pri-csv-validator-1', auth.uid()
    )$$,
    'Manager can submit evidence for an assigned branch'
);

SELECT lives_ok(
    $$INSERT INTO public.branch_operating_calendar_evidence (
        organization_id, supermarket_id, batch_id, business_date,
        operating_status, source_row_number
    )
    SELECT 950001, 950001, id, DATE '2026-12-01',
           'expected_reporting_day', 2
      FROM public.operational_evidence_batches
     WHERE content_sha256 = repeat('b', 64)$$,
    'Manager can append normalized calendar rows to their pending batch'
);

SELECT throws_ok(
    $$INSERT INTO public.operational_evidence_review_events (
        organization_id, supermarket_id, batch_id, event_type,
        actor_id, reason, batch_sha256
    )
    SELECT organization_id, supermarket_id, id, 'approved',
           auth.uid(), 'Manager cannot review', content_sha256
      FROM public.operational_evidence_batches
     WHERE content_sha256 = repeat('a', 64)$$,
    '42501',
    NULL,
    'Manager cannot review evidence with the default role'
);

-- Owner A reviews Manager's batch. Self-review remains prohibited.
SELECT set_config(
    'request.jwt.claim.sub',
    '95000000-0000-0000-0000-000000000001',
    true
);

SELECT lives_ok(
    $$INSERT INTO public.operational_evidence_review_events (
        organization_id, supermarket_id, batch_id, event_type,
        actor_id, reason, batch_sha256
    )
    SELECT organization_id, supermarket_id, id, 'approved',
           auth.uid(), 'Calendar source reviewed', content_sha256
      FROM public.operational_evidence_batches
     WHERE content_sha256 = repeat('b', 64)$$,
    'Owner can approve a different user''s pending batch'
);

SELECT is(
    (SELECT status FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('b', 64)),
    'approved',
    'Approval transitions the batch to approved'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_review_events
      WHERE batch_sha256 = repeat('b', 64)
        AND event_type = 'approved'
        AND actor_id = auth.uid()),
    1::bigint,
    'Approval is retained in append-only review history'
);

-- Tenant B's evidence is invisible to Tenant A and cannot be inserted into A.
SELECT set_config(
    'request.jwt.claim.sub',
    '95000000-0000-0000-0000-000000000005',
    true
);

SELECT lives_ok(
    $$INSERT INTO public.operational_evidence_batches (
        organization_id, supermarket_id, evidence_kind, source_category,
        content_sha256, byte_size, coverage_start, coverage_end,
        validator_version, submitted_by
    ) VALUES (
        950002, 950002, 'branch_calendar', 'branch_manager_attestation',
        repeat('c', 64), 64, DATE '2026-12-01', DATE '2026-12-31',
        'pri-csv-validator-1', auth.uid()
    )$$,
    'Tenant B Owner can submit within Tenant B'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '95000000-0000-0000-0000-000000000001',
    true
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('c', 64)),
    0::bigint,
    'Tenant A cannot read Tenant B evidence'
);

SELECT throws_ok(
    $$INSERT INTO public.operational_evidence_batches (
        organization_id, supermarket_id, evidence_kind, source_category,
        content_sha256, byte_size, coverage_start, coverage_end,
        validator_version, submitted_by
    ) VALUES (
        950002, 950002, 'branch_calendar', 'branch_manager_attestation',
        repeat('d', 64), 64, DATE '2026-12-01', DATE '2026-12-31',
        'pri-csv-validator-1', auth.uid()
    )$$,
    '42501',
    NULL,
    'Tenant A cannot submit evidence for Tenant B'
);

-- A valid assortment batch cannot reference a product from another branch.
SELECT lives_ok(
    $$INSERT INTO public.operational_evidence_batches (
        organization_id, supermarket_id, evidence_kind, source_category,
        content_sha256, byte_size, coverage_start, coverage_end,
        validator_version, submitted_by
    ) VALUES (
        950001, 950001, 'product_assortment', 'catalog_attestation',
        repeat('e', 64), 64, DATE '2026-12-01', DATE '2026-12-31',
        'pri-csv-validator-1', auth.uid()
    )$$,
    'Owner can create an assortment batch for their branch'
);

SELECT throws_ok(
    $$INSERT INTO public.branch_product_assortment_evidence (
        organization_id, supermarket_id, batch_id, product_id,
        assortment_status, effective_start
    )
    SELECT 950001, 950001, id, 950102, 'assorted', DATE '2026-12-01'
      FROM public.operational_evidence_batches
     WHERE content_sha256 = repeat('e', 64)$$,
    '23503',
    NULL,
    'An assortment assertion cannot reference a product from another branch'
);

-- Immutable payload and event history are not directly mutable by clients.
SELECT ok(
    NOT has_table_privilege(
        'authenticated', 'public.operational_evidence_batches', 'UPDATE'
    ),
    'authenticated has no direct UPDATE grant on immutable batches'
);

SELECT ok(
    NOT has_table_privilege(
        'authenticated', 'public.operational_evidence_batches', 'DELETE'
    ),
    'authenticated has no direct DELETE grant on immutable batches'
);

SELECT ok(
    NOT has_table_privilege(
        'authenticated', 'public.operational_evidence_review_events', 'UPDATE'
    )
    AND NOT has_table_privilege(
        'authenticated', 'public.operational_evidence_review_events', 'DELETE'
    ),
    'authenticated cannot update or delete append-only review events'
);

SELECT throws_ok(
    $$UPDATE public.operational_evidence_batches
         SET source_category = 'tampered'
       WHERE content_sha256 = repeat('a', 64)$$,
    '42501',
    NULL,
    'Direct mutation of an evidence batch is denied'
);

SELECT throws_ok(
    $$DELETE FROM public.operational_evidence_review_events
       WHERE batch_sha256 = repeat('a', 64)$$,
    '42501',
    NULL,
    'Direct deletion of review history is denied'
);

SELECT * FROM finish();

ROLLBACK;
