BEGIN;

SELECT plan(12);

-- =========================================================
-- FIXTURES: dos organizaciones completamente independientes
-- =========================================================

INSERT INTO auth.users (id)
VALUES
    ('91000000-0000-0000-0000-000000000001'),
    ('91000000-0000-0000-0000-000000000002');

INSERT INTO public.organizations (
    id, name, slug, is_active, subscription_plan
)
VALUES
    (910001, 'PRI Test Organization A', 'pri-test-org-a', true, 'free'),
    (910002, 'PRI Test Organization B', 'pri-test-org-b', true, 'free');

-- El trigger de organizaciones crea automáticamente los roles.
-- Asignamos el rol Owner correspondiente a cada organización.
INSERT INTO public.profiles (
    id, full_name, role, is_active
)
VALUES
    ('91000000-0000-0000-0000-000000000001', 'PRI Test Owner A', 'owner', true),
    ('91000000-0000-0000-0000-000000000002', 'PRI Test Owner B', 'owner', true)
ON CONFLICT (id) DO UPDATE
SET full_name=EXCLUDED.full_name,
    role=EXCLUDED.role,
    is_active=EXCLUDED.is_active;

INSERT INTO public.organization_members (
    organization_id, user_id, role_id, is_active
)
SELECT
    o.id,
    CASE o.id
        WHEN 910001 THEN '91000000-0000-0000-0000-000000000001'::uuid
        WHEN 910002 THEN '91000000-0000-0000-0000-000000000002'::uuid
    END,
    r.id,
    true
FROM public.organizations o
JOIN public.roles r
    ON r.organization_id = o.id
   AND r.slug = 'owner'
WHERE o.id IN (910001, 910002);

INSERT INTO public."Supermarkets" (
    id, organization_id, name, slug, is_active
)
VALUES
    (920001, 910001, 'PRI Test Branch A', 'pri-test-branch-a', true),
    (920002, 910002, 'PRI Test Branch B', 'pri-test-branch-b', true);

-- =========================================================
-- TESTS: OWNER A
-- =========================================================

SET LOCAL ROLE authenticated;

SELECT set_config(
    'request.jwt.claim.sub',
    '91000000-0000-0000-0000-000000000001',
    true
);

SELECT is(
    private.can_manage_org(910001),
    true,
    'Owner A puede administrar su organización'
);

SELECT is(
    private.can_manage_org(910002),
    false,
    'Owner A no puede administrar la organización B'
);

SELECT is(
    private.can_access_supermarket(920001),
    true,
    'Owner A puede acceder a su sucursal'
);

SELECT is(
    private.can_access_supermarket(920002),
    false,
    'Owner A no puede acceder a la sucursal B'
);

SELECT is(
    (SELECT count(*) FROM public.organizations
     WHERE slug LIKE 'pri-test-org-%'),
    1::bigint,
    'RLS solo muestra la organización A al Owner A'
);

SELECT is(
    (SELECT count(*) FROM public."Supermarkets"
     WHERE id IN (920001, 920002)),
    1::bigint,
    'RLS solo muestra la sucursal A al Owner A'
);

-- =========================================================
-- TESTS: OWNER B
-- =========================================================

SELECT set_config(
    'request.jwt.claim.sub',
    '91000000-0000-0000-0000-000000000002',
    true
);

SELECT is(
    private.can_manage_org(910002),
    true,
    'Owner B puede administrar su organización'
);

SELECT is(
    private.can_manage_org(910001),
    false,
    'Owner B no puede administrar la organización A'
);

SELECT is(
    private.can_access_supermarket(920002),
    true,
    'Owner B puede acceder a su sucursal'
);

SELECT is(
    private.can_access_supermarket(920001),
    false,
    'Owner B no puede acceder a la sucursal A'
);

SELECT is(
    (SELECT count(*) FROM public.organizations
     WHERE slug LIKE 'pri-test-org-%'),
    1::bigint,
    'RLS solo muestra la organización B al Owner B'
);

SELECT is(
    (SELECT count(*) FROM public."Supermarkets"
     WHERE id IN (920001, 920002)),
    1::bigint,
    'RLS solo muestra la sucursal B al Owner B'
);

SELECT * FROM finish();

ROLLBACK;
