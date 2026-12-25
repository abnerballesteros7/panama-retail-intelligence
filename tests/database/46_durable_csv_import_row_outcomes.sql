BEGIN;

SELECT plan(10);

INSERT INTO auth.users (id, email)
VALUES
    ('99100000-0000-0000-0000-000000000001', 'durable-outcomes.owner.a@example.test'),
    ('99100000-0000-0000-0000-000000000002', 'durable-outcomes.owner.b@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (991001, 'Durable Outcomes Tenant A', 'durable-outcomes-tenant-a', true, 'free'),
    (991002, 'Durable Outcomes Tenant B', 'durable-outcomes-tenant-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('99100000-0000-0000-0000-000000000001', 'Durable Outcomes Owner A', 'owner', true),
    ('99100000-0000-0000-0000-000000000002', 'Durable Outcomes Owner B', 'owner', true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 991001, '99100000-0000-0000-0000-000000000001'::uuid, r.id, true
FROM public.roles r WHERE r.organization_id = 991001 AND r.slug = 'owner';

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 991002, '99100000-0000-0000-0000-000000000002'::uuid, r.id, true
FROM public.roles r WHERE r.organization_id = 991002 AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (991001, 991001, 'Durable Outcomes Branch A', 'durable-outcomes-a', true),
    (991002, 991002, 'Durable Outcomes Branch B', 'durable-outcomes-b', true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '99100000-0000-0000-0000-000000000001', true);

INSERT INTO public.csv_imports (
    id, supermarket_id, uploaded_by, file_name, import_type, status,
    rows_processed, rows_failed
)
VALUES (991001, 991001, auth.uid(), 'outcomes.csv', 'products', 'processing', 0, 0);

RESET ROLE;
SET LOCAL ROLE service_role;
INSERT INTO public.products (id, supermarket_id, name, sku, is_active)
VALUES (991101, 991001, 'Outcome fixture product', 'OUTCOME-991101', true);
INSERT INTO public.csv_import_rows (
    import_id, supermarket_id, source_row_number, status,
    target_table, target_record_id, created_by
)
VALUES (
    991001, 991001, 2, 'committed', 'products', 991101,
    '99100000-0000-0000-0000-000000000001'
);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '99100000-0000-0000-0000-000000000001', true);

SELECT is(
    public.pri_record_import_row_outcomes(
        991001, 991001,
        '[{"source_row_number":2,"status":"rejected","error_code":"WRITE_REJECTED"},{"source_row_number":3,"status":"rejected","error_code":"VALIDATION_ERROR"},{"source_row_number":4,"status":"unknown","error_code":"UNKNOWN_RPC_OUTCOME"}]'::jsonb
    )->>'recorded',
    '2',
    'Registra rechazos y resultados desconocidos en lote'
);

SELECT is(
    (SELECT status FROM public.csv_import_rows WHERE import_id=991001 AND source_row_number=2),
    'committed',
    'Nunca sobrescribe una fila committed'
);

SELECT is(
    (SELECT status FROM public.csv_import_rows WHERE import_id=991001 AND source_row_number=3),
    'rejected',
    'Persiste el estado rejected'
);

SELECT is(
    (SELECT status FROM public.csv_import_rows WHERE import_id=991001 AND source_row_number=4),
    'unknown',
    'Persiste el estado unknown'
);

SELECT is(
    public.pri_record_import_row_outcomes(
        991001, 991001,
        '[{"source_row_number":2,"status":"unknown","error_code":"UNKNOWN_RPC_OUTCOME"},{"source_row_number":3,"status":"unknown","error_code":"UNKNOWN_RPC_OUTCOME"}]'::jsonb
    )->>'preserved_terminal',
    '2',
    'Los estados terminales existentes permanecen inmutables'
);

SELECT throws_ok(
    $q$SELECT public.pri_record_import_row_outcomes(
        991001, 991001,
        '[{"source_row_number":5,"status":"rejected","error_code":"VALIDATION_ERROR"},{"source_row_number":5,"status":"unknown","error_code":"UNKNOWN_RPC_OUTCOME"}]'::jsonb
    )$q$,
    '22023', NULL,
    'Rechaza lotes con números de fila duplicados'
);

SELECT throws_ok(
    $q$SELECT public.pri_record_import_row_outcomes(
        991001, 991001,
        '[{"source_row_number":5,"status":"rejected","error_code":"RAW_EXCEPTION_TEXT"}]'::jsonb
    )$q$,
    '22023', NULL,
    'Rechaza códigos de error fuera de la lista permitida'
);

SELECT throws_ok(
    $q$SELECT public.pri_record_import_row_outcomes(
        991001, 991001,
        '[{"source_row_number":5.5,"status":"rejected","error_code":"VALIDATION_ERROR"}]'::jsonb
    )$q$,
    '22023', NULL,
    'Rechaza números de fila fraccionarios'
);

SELECT throws_ok(
    $q$SELECT public.pri_record_import_row_outcomes(
        991001, 991002,
        '[{"source_row_number":5,"status":"rejected","error_code":"VALIDATION_ERROR"}]'::jsonb
    )$q$,
    '42501', NULL,
    'Impide registrar resultados en otra sucursal/tenant'
);

SELECT ok(
    has_function_privilege('authenticated',
        'public.pri_record_import_row_outcomes(bigint,bigint,jsonb)', 'EXECUTE')
    AND NOT has_function_privilege('anon',
        'public.pri_record_import_row_outcomes(bigint,bigint,jsonb)', 'EXECUTE'),
    'Solo authenticated y service_role reciben EXECUTE del adaptador'
);

SELECT * FROM finish();
ROLLBACK;
