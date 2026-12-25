BEGIN;

SELECT plan(24);

INSERT INTO auth.users (id, email)
VALUES
    ('96000000-0000-0000-0000-000000000001', 'submission.owner.a@example.test'),
    ('96000000-0000-0000-0000-000000000002', 'submission.manager.a@example.test'),
    ('96000000-0000-0000-0000-000000000003', 'submission.employee.a@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (960001, 'Submission Tenant A', 'submission-tenant-a', true, 'free'),
    (960002, 'Submission Tenant B', 'submission-tenant-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('96000000-0000-0000-0000-000000000001', 'Submission Owner A', 'owner', true),
    ('96000000-0000-0000-0000-000000000002', 'Submission Manager A', 'manager', true),
    ('96000000-0000-0000-0000-000000000003', 'Submission Employee A', 'employee', true)
ON CONFLICT (id) DO UPDATE
SET full_name = EXCLUDED.full_name,
    role = EXCLUDED.role,
    is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 960001, u.user_id, r.id, true
FROM (
    VALUES
      ('96000000-0000-0000-0000-000000000001'::uuid, 'owner'::text),
      ('96000000-0000-0000-0000-000000000002'::uuid, 'manager'::text),
      ('96000000-0000-0000-0000-000000000003'::uuid, 'employee'::text)
) AS u(user_id, role_slug)
JOIN public.roles r
  ON r.organization_id = 960001
 AND r.slug = u.role_slug;

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (960001, 960001, 'Submission Branch A', 'submission-branch-a', true),
    (960002, 960002, 'Submission Branch B', 'submission-branch-b', true);

INSERT INTO public.user_supermarket_access (user_id, supermarket_id, is_active)
VALUES
    ('96000000-0000-0000-0000-000000000002', 960001, true),
    ('96000000-0000-0000-0000-000000000003', 960001, true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES
    (960101, 960001, 'SUB-A-001', 'Submission Product A', true),
    (960201, 960002, 'SUB-B-001', 'Submission Product B', true);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '96000000-0000-0000-0000-000000000002',
    true
);

SELECT lives_ok(
    $$SELECT public.submit_operational_evidence_batch(
        960001, 960001, 'branch_calendar', 'branch_manager_attestation',
        'December operating calendar', 'calendar.csv', repeat('a', 64), 128,
        DATE '2026-12-01', DATE '2026-12-02',
        '[
          {"business_date":"2026-12-01","operating_status":"expected_reporting_day","source_reference":"calendar source","source_row_number":2},
          {"business_date":"2026-12-02","operating_status":"confirmed_closed","source_reference":"closure record","source_row_number":3}
        ]'::jsonb,
        '[]'::jsonb
    )$$,
    'Manager can atomically submit a complete calendar for an assigned branch'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('a', 64)),
    1::bigint,
    'Atomic calendar submission creates exactly one batch'
);

SELECT is(
    (SELECT count(*)
       FROM public.branch_operating_calendar_evidence e
       JOIN public.operational_evidence_batches b ON b.id = e.batch_id
      WHERE b.content_sha256 = repeat('a', 64)),
    2::bigint,
    'Atomic calendar submission persists every normalized date'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_review_events
      WHERE batch_sha256 = repeat('a', 64)
        AND event_type = 'submitted'),
    1::bigint,
    'Atomic calendar submission records its submission event'
);

SELECT is(
    (SELECT validator_version FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('a', 64)),
    'pri-evidence-submission-v1',
    'Validator version is assigned by the database submission function'
);

SELECT throws_ok(
    $$INSERT INTO public.operational_evidence_review_events (
        organization_id, supermarket_id, batch_id, event_type,
        actor_id, reason, batch_sha256
    )
    SELECT organization_id, supermarket_id, id, 'approved',
           auth.uid(), 'Manager review attempt', content_sha256
      FROM public.operational_evidence_batches
     WHERE content_sha256 = repeat('a', 64)$$,
    '42501',
    NULL,
    'Manager cannot review evidence with the default role'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '96000000-0000-0000-0000-000000000001',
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
     WHERE content_sha256 = repeat('a', 64)$$,
    'Owner can review a different user submission'
);

SELECT is(
    (SELECT status FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('a', 64)),
    'approved',
    'Review event transitions the batch to approved'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '96000000-0000-0000-0000-000000000002',
    true
);

SELECT lives_ok(
    $$SELECT public.submit_operational_evidence_batch(
        960001, 960001, 'branch_calendar', 'branch_manager_attestation',
        'Corrected December operating calendar', 'calendar-correction.csv',
        repeat('3', 64), 132, DATE '2026-12-01', DATE '2026-12-02',
        '[
          {"business_date":"2026-12-01","operating_status":"expected_reporting_day","source_reference":"corrected calendar","source_row_number":2},
          {"business_date":"2026-12-02","operating_status":"expected_reporting_day","source_reference":"corrected calendar","source_row_number":3}
        ]'::jsonb,
        '[]'::jsonb,
        (SELECT id FROM public.operational_evidence_batches
          WHERE content_sha256 = repeat('a', 64))
    )$$,
    'Manager can submit a corrected immutable version of approved evidence'
);

SELECT is(
    (SELECT status FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('a', 64)),
    'superseded',
    'The prior approved version becomes superseded, not overwritten'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_review_events
      WHERE batch_sha256 = repeat('a', 64)
        AND event_type = 'superseded'),
    1::bigint,
    'Supersession is recorded in append-only review history'
);

SELECT is(
    (SELECT status FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('3', 64)),
    'pending',
    'A corrected version starts pending a new review'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '96000000-0000-0000-0000-000000000002',
    true
);

SELECT throws_ok(
    $$SELECT public.submit_operational_evidence_batch(
        960001, 960001, 'branch_calendar', 'branch_manager_attestation',
        'Incomplete calendar', 'incomplete.csv', repeat('b', 64), 64,
        DATE '2026-12-01', DATE '2026-12-02',
        '[{"business_date":"2026-12-01","operating_status":"expected_reporting_day","source_reference":"calendar source","source_row_number":2}]'::jsonb,
        '[]'::jsonb
    )$$,
    '23514',
    NULL,
    'Incomplete calendar coverage is rejected before submission'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('b', 64)),
    0::bigint,
    'Failed calendar submission leaves no orphan batch'
);

SELECT throws_ok(
    $$SELECT public.submit_operational_evidence_batch(
        960002, 960002, 'branch_calendar', 'branch_manager_attestation',
        'Cross-tenant attempt', 'cross-tenant.csv', repeat('c', 64), 64,
        DATE '2026-12-01', DATE '2026-12-01',
        '[{"business_date":"2026-12-01","operating_status":"expected_reporting_day","source_reference":"calendar source","source_row_number":2}]'::jsonb,
        '[]'::jsonb
    )$$,
    '42501',
    NULL,
    'Manager cannot submit evidence for another tenant branch'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '96000000-0000-0000-0000-000000000003',
    true
);

SELECT throws_ok(
    $$SELECT public.submit_operational_evidence_batch(
        960001, 960001, 'branch_calendar', 'branch_manager_attestation',
        'Employee attempt', 'employee.csv', repeat('d', 64), 64,
        DATE '2026-12-01', DATE '2026-12-01',
        '[{"business_date":"2026-12-01","operating_status":"expected_reporting_day","source_reference":"calendar source","source_row_number":2}]'::jsonb,
        '[]'::jsonb
    )$$,
    '42501',
    NULL,
    'Employee without submit permission cannot create evidence'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '96000000-0000-0000-0000-000000000002',
    true
);

SELECT lives_ok(
    $$SELECT public.submit_operational_evidence_batch(
        960001, 960001, 'product_assortment', 'supplier_catalog_export',
        'December assortment', 'assortment.csv', repeat('e', 64), 96,
        DATE '2026-12-01', DATE '2026-12-02',
        '[]'::jsonb,
        '[
          {"product_id":960101,"assortment_status":"assorted","effective_start":"2026-12-01","effective_end":"2026-12-02","source_reference":"ERP catalog","source_row_number":2}
        ]'::jsonb
    )$$,
    'Manager can atomically submit complete assortment for every branch product'
);

SELECT is(
    (SELECT count(*)
       FROM public.branch_product_assortment_evidence e
       JOIN public.operational_evidence_batches b ON b.id = e.batch_id
      WHERE b.content_sha256 = repeat('e', 64)),
    1::bigint,
    'Atomic assortment submission persists normalized product intervals'
);

SELECT throws_ok(
    $$SELECT public.submit_operational_evidence_batch(
        960001, 960001, 'product_assortment', 'supplier_catalog_export',
        'Incomplete assortment', 'incomplete-assortment.csv', repeat('f', 64), 64,
        DATE '2026-12-01', DATE '2026-12-02',
        '[]'::jsonb,
        '[
          {"product_id":960101,"assortment_status":"assorted","effective_start":"2026-12-01","effective_end":"2026-12-01","source_reference":"ERP catalog","source_row_number":2}
        ]'::jsonb
    )$$,
    '23514',
    NULL,
    'Assortment intervals must cover the entire declared period'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('f', 64)),
    0::bigint,
    'Failed assortment submission rolls back its parent batch'
);

SELECT throws_ok(
    $$SELECT public.submit_operational_evidence_batch(
        960001, 960001, 'product_assortment', 'supplier_catalog_export',
        'Overlapping assortment', 'overlap.csv', repeat('2', 64), 96,
        DATE '2026-12-01', DATE '2026-12-02',
        '[]'::jsonb,
        '[
          {"product_id":960101,"assortment_status":"assorted","effective_start":"2026-12-01","effective_end":"2026-12-02","source_reference":"ERP catalog","source_row_number":2},
          {"product_id":960101,"assortment_status":"not_assorted","effective_start":"2026-12-02","effective_end":"2026-12-02","source_reference":"ERP correction","source_row_number":3}
        ]'::jsonb
    )$$,
    '23514',
    NULL,
    'Overlapping assortment intervals are rejected'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('2', 64)),
    0::bigint,
    'Overlapping assortment rejection rolls back the batch'
);

SELECT throws_ok(
    $$SELECT public.submit_operational_evidence_batch(
        960001, 960001, 'product_assortment', 'supplier_catalog_export',
        'Foreign product attempt', 'foreign-product.csv', repeat('1', 64), 64,
        DATE '2026-12-01', DATE '2026-12-02',
        '[]'::jsonb,
        '[
          {"product_id":960201,"assortment_status":"assorted","effective_start":"2026-12-01","effective_end":"2026-12-02","source_reference":"ERP catalog","source_row_number":2}
        ]'::jsonb
    )$$,
    '23503',
    NULL,
    'Assortment cannot reference a product from another branch'
);

SELECT ok(
    NOT (
        SELECT prosecdef
        FROM pg_proc
        WHERE oid = 'public.submit_operational_evidence_batch(bigint,bigint,text,text,text,text,text,bigint,date,date,jsonb,jsonb,bigint)'::regprocedure
    ),
    'Submission RPC executes as invoker so RLS remains active'
);

SELECT * FROM finish();

ROLLBACK;
