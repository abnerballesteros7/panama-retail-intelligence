BEGIN;

SELECT plan(18);

INSERT INTO auth.users (id, email)
VALUES
    ('97000000-0000-0000-0000-000000000001', 'availability.manager.a@example.test'),
    ('97000000-0000-0000-0000-000000000002', 'availability.owner.a@example.test'),
    ('97000000-0000-0000-0000-000000000003', 'availability.employee.a@example.test'),
    ('97000000-0000-0000-0000-000000000004', 'availability.owner.b@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (970001, 'Availability Tenant A', 'availability-tenant-a', true, 'free'),
    (970002, 'Availability Tenant B', 'availability-tenant-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('97000000-0000-0000-0000-000000000001', 'Availability Manager A', 'manager', true),
    ('97000000-0000-0000-0000-000000000002', 'Availability Owner A', 'owner', true),
    ('97000000-0000-0000-0000-000000000003', 'Availability Employee A', 'employee', true),
    ('97000000-0000-0000-0000-000000000004', 'Availability Owner B', 'owner', true)
ON CONFLICT (id) DO UPDATE
SET full_name = EXCLUDED.full_name,
    role = EXCLUDED.role,
    is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 970001, u.user_id, r.id, true
FROM (
    VALUES
      ('97000000-0000-0000-0000-000000000001'::uuid, 'manager'::text),
      ('97000000-0000-0000-0000-000000000002'::uuid, 'owner'::text),
      ('97000000-0000-0000-0000-000000000003'::uuid, 'employee'::text)
) AS u(user_id, role_slug)
JOIN public.roles r
  ON r.organization_id = 970001
 AND r.slug = u.role_slug;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 970002, '97000000-0000-0000-0000-000000000004'::uuid, r.id, true
FROM public.roles r
WHERE r.organization_id = 970002
  AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (970001, 970001, 'Availability Branch A', 'availability-branch-a', true),
    (970002, 970002, 'Availability Branch B', 'availability-branch-b', true);

INSERT INTO public.user_supermarket_access (user_id, supermarket_id, is_active)
VALUES
    ('97000000-0000-0000-0000-000000000001', 970001, true),
    ('97000000-0000-0000-0000-000000000003', 970001, true);

INSERT INTO public.products (id, supermarket_id, sku, name, is_active)
VALUES
    (970101, 970001, 'AVAIL-A-001', 'Availability Product A', true),
    (970201, 970002, 'AVAIL-B-001', 'Availability Product B', true);

SET LOCAL ROLE authenticated;
SELECT set_config(
    'request.jwt.claim.sub',
    '97000000-0000-0000-0000-000000000001',
    true
);

SELECT lives_ok(
    $$SELECT public.submit_product_availability_evidence_batch(
        970001, 970001, 'pos_availability_export',
        'POS export 2026-12-01', 'availability.csv', repeat('a', 64), 1024,
        DATE '2026-12-01', DATE '2026-12-02',
        '[
          {
            "product_id":970101,
            "observation_kind":"point",
            "availability_status":"possible_stockout",
            "observed_at":"2026-12-01T10:00:00-05:00",
            "source_reference":"POS row 2",
            "source_row_number":2
          },
          {
            "product_id":970101,
            "observation_kind":"interval",
            "availability_status":"confirmed_stockout",
            "starts_at":"2026-12-01T11:00:00-05:00",
            "ends_at":"2026-12-01T12:00:00-05:00",
            "source_reference":"POS row 3",
            "source_row_number":3
          }
        ]'::jsonb
    )$$,
    'Manager can atomically submit point and interval availability evidence'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('a', 64)
        AND evidence_kind = 'product_availability'),
    1::bigint,
    'Availability submission creates exactly one immutable batch'
);

SELECT is(
    (SELECT count(*)
       FROM public.branch_product_availability_evidence e
       JOIN public.operational_evidence_batches b ON b.id = e.batch_id
      WHERE b.content_sha256 = repeat('a', 64)),
    2::bigint,
    'Availability submission persists all normalized events'
);

SELECT is(
    (SELECT status FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('a', 64)),
    'pending',
    'Availability evidence starts pending, never approved by its payload'
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_review_events
      WHERE batch_sha256 = repeat('a', 64)
        AND event_type = 'submitted'
        AND actor_id = auth.uid()),
    1::bigint,
    'Availability submission creates a server-authored submission event'
);

SELECT throws_ok(
    $$SELECT public.submit_product_availability_evidence_batch(
        970001, 970001, 'pos_availability_export',
        'Bad timestamp', 'bad.csv', repeat('b', 64), 100,
        DATE '2026-12-01', DATE '2026-12-01',
        '[{
          "product_id":970101,
          "observation_kind":"point",
          "availability_status":"possible_stockout",
          "observed_at":"2026-12-01T10:00:00",
          "source_reference":"row 1"
        }]'::jsonb
    )$$,
    '23514',
    NULL,
    'Timezone-naive point timestamps are rejected'
);

SELECT throws_ok(
    $$SELECT public.submit_product_availability_evidence_batch(
        970001, 970001, 'pos_availability_export',
        'Bad interval', 'bad.csv', repeat('c', 64), 100,
        DATE '2026-12-01', DATE '2026-12-01',
        '[{
          "product_id":970101,
          "observation_kind":"interval",
          "availability_status":"confirmed_stockout",
          "starts_at":"2026-12-01T12:00:00-05:00",
          "ends_at":"2026-12-01T11:00:00-05:00",
          "source_reference":"row 1"
        }]'::jsonb
    )$$,
    '23514',
    NULL,
    'Intervals with end not later than start are rejected'
);

SELECT throws_ok(
    $$SELECT public.submit_product_availability_evidence_batch(
        970001, 970001, 'pos_availability_export',
        'Cross-branch product', 'bad.csv', repeat('d', 64), 100,
        DATE '2026-12-01', DATE '2026-12-01',
        '[{
          "product_id":970201,
          "observation_kind":"point",
          "availability_status":"possible_stockout",
          "observed_at":"2026-12-01T10:00:00-05:00",
          "source_reference":"row 1"
        }]'::jsonb
    )$$,
    '23514',
    NULL,
    'A product from another tenant branch is rejected'
);

SELECT throws_ok(
    $$SELECT public.submit_product_availability_evidence_batch(
        970001, 970001, 'pos_availability_export',
        'Invalid status', 'bad.csv', repeat('e', 64), 100,
        DATE '2026-12-01', DATE '2026-12-01',
        '[{
          "product_id":970101,
          "observation_kind":"point",
          "availability_status":"in_stock_maybe",
          "observed_at":"2026-12-01T10:00:00-05:00",
          "source_reference":"row 1"
        }]'::jsonb
    )$$,
    '23514',
    NULL,
    'Unknown availability states are rejected'
);

SELECT throws_ok(
    $$SELECT public.submit_product_availability_evidence_batch(
        970001, 970001, 'pos_availability_export',
        'Invalid digest', 'bad.csv', 'not-a-sha256', 100,
        DATE '2026-12-01', DATE '2026-12-01',
        '[{
          "product_id":970101,
          "observation_kind":"point",
          "availability_status":"possible_stockout",
          "observed_at":"2026-12-01T10:00:00-05:00",
          "source_reference":"row 1"
        }]'::jsonb
    )$$,
    '23514',
    NULL,
    'Invalid batch digests are rejected'
);

SELECT throws_ok(
    $$SELECT public.submit_product_availability_evidence_batch(
        970001, 970001, 'pos_availability_export',
        '   ', 'bad.csv', repeat('9', 64), 100,
        DATE '2026-12-01', DATE '2026-12-01',
        '[{
          "product_id":970101,
          "observation_kind":"point",
          "availability_status":"possible_stockout",
          "observed_at":"2026-12-01T10:00:00-05:00",
          "source_reference":"row 1"
        }]'::jsonb
    )$$,
    '23514',
    NULL,
    'A blank batch source reference is rejected'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '97000000-0000-0000-0000-000000000002',
    true
);

SELECT lives_ok(
    $$INSERT INTO public.operational_evidence_review_events (
        organization_id, supermarket_id, batch_id, event_type,
        actor_id, reason, batch_sha256
    )
    SELECT organization_id, supermarket_id, id, 'approved',
           auth.uid(), 'Availability source reviewed', content_sha256
      FROM public.operational_evidence_batches
     WHERE content_sha256 = repeat('a', 64)$$,
    'A different authorized Owner can approve the submitted availability batch'
);

SELECT is(
    (SELECT status FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('a', 64)),
    'approved',
    'Approval updates the availability batch state'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '97000000-0000-0000-0000-000000000003',
    true
);

SELECT throws_ok(
    $$SELECT public.submit_product_availability_evidence_batch(
        970001, 970001, 'pos_availability_export',
        'Employee attempt', 'bad.csv', repeat('f', 64), 100,
        DATE '2026-12-01', DATE '2026-12-01',
        '[{
          "product_id":970101,
          "observation_kind":"point",
          "availability_status":"possible_stockout",
          "observed_at":"2026-12-01T10:00:00-05:00",
          "source_reference":"row 1"
        }]'::jsonb
    )$$,
    '42501',
    NULL,
    'Employee without submit permission cannot submit availability evidence'
);

SELECT set_config(
    'request.jwt.claim.sub',
    '97000000-0000-0000-0000-000000000004',
    true
);

SELECT is(
    (SELECT count(*) FROM public.operational_evidence_batches
      WHERE content_sha256 = repeat('a', 64)),
    0::bigint,
    'Tenant B cannot read Tenant A availability batches'
);

SELECT ok(
    (SELECT relrowsecurity
       FROM pg_class
      WHERE oid = 'public.branch_product_availability_evidence'::regclass),
    'Availability evidence table has row-level security enabled'
);

SELECT ok(
    NOT has_table_privilege(
        'authenticated',
        'public.branch_product_availability_evidence',
        'UPDATE'
    ),
    'Authenticated users cannot update immutable availability evidence'
);

SELECT ok(
    NOT has_table_privilege(
        'authenticated',
        'public.branch_product_availability_evidence',
        'DELETE'
    ),
    'Authenticated users cannot delete immutable availability evidence'
);

SELECT * FROM finish();

ROLLBACK;
