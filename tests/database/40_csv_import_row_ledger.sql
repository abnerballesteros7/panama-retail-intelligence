BEGIN;

SELECT plan(20);

INSERT INTO auth.users (id, email)
VALUES
    ('99000000-0000-0000-0000-000000000001', 'row-ledger.owner.a@example.test'),
    ('99000000-0000-0000-0000-000000000002', 'row-ledger.owner.b@example.test');

INSERT INTO public.organizations (id, name, slug, is_active, subscription_plan)
VALUES
    (990001, 'Row Ledger Tenant A', 'row-ledger-tenant-a', true, 'free'),
    (990002, 'Row Ledger Tenant B', 'row-ledger-tenant-b', true, 'free');

INSERT INTO public.profiles (id, full_name, role, is_active)
VALUES
    ('99000000-0000-0000-0000-000000000001', 'Row Ledger Owner A', 'owner', true),
    ('99000000-0000-0000-0000-000000000002', 'Row Ledger Owner B', 'owner', true)
ON CONFLICT (id) DO UPDATE
SET full_name=EXCLUDED.full_name,
    role=EXCLUDED.role,
    is_active=EXCLUDED.is_active;

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 990001, '99000000-0000-0000-0000-000000000001'::uuid, r.id, true
  FROM public.roles r WHERE r.organization_id = 990001 AND r.slug = 'owner';

INSERT INTO public.organization_members (organization_id, user_id, role_id, is_active)
SELECT 990002, '99000000-0000-0000-0000-000000000002'::uuid, r.id, true
  FROM public.roles r WHERE r.organization_id = 990002 AND r.slug = 'owner';

INSERT INTO public."Supermarkets" (id, organization_id, name, slug, is_active)
VALUES
    (990001, 990001, 'Row Ledger Branch A', 'row-ledger-branch-a', true),
    (990002, 990002, 'Row Ledger Branch B', 'row-ledger-branch-b', true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '99000000-0000-0000-0000-000000000001', true);

INSERT INTO public.csv_imports (
    id, supermarket_id, uploaded_by, file_name, import_type, status,
    rows_processed, rows_failed
)
VALUES
    (990001, 990001, auth.uid(), 'rows-a.csv', 'products', 'processing', 0, 0);

SELECT ok(
    (SELECT relrowsecurity FROM pg_class WHERE oid = 'public.csv_import_rows'::regclass),
    'El ledger tiene RLS habilitado'
);

SELECT ok(
    has_table_privilege('authenticated', 'public.csv_import_rows', 'SELECT')
    AND NOT has_table_privilege('authenticated', 'public.csv_import_rows', 'INSERT')
    AND NOT has_table_privilege('authenticated', 'public.csv_import_rows', 'UPDATE')
    AND NOT has_table_privilege('authenticated', 'public.csv_import_rows', 'DELETE'),
    'Authenticated solo tiene lectura directa del ledger'
);

SELECT ok(
    NOT has_table_privilege('anon', 'public.csv_import_rows', 'SELECT')
    AND NOT has_table_privilege('anon', 'public.csv_import_rows', 'INSERT'),
    'Anon no tiene acceso al ledger'
);

SELECT ok(
    NOT EXISTS (
        SELECT 1
          FROM pg_constraint c
         WHERE c.contype = 'f'
           AND c.conrelid = 'public.csv_import_rows'::regclass
           AND NOT EXISTS (
               SELECT 1
                 FROM pg_index i
                WHERE i.indrelid = c.conrelid
                  AND i.indisvalid
                  AND i.indisready
                  AND i.indpred IS NULL
                  AND (
                      SELECT array_agg(k.attnum ORDER BY k.ord)
                        FROM unnest(i.indkey::smallint[])
                             WITH ORDINALITY AS k(attnum, ord)
                       WHERE k.ord <= cardinality(c.conkey)
                  ) = c.conkey
           )
    ),
    'Cada clave foránea del ledger tiene un índice compatible'
);

SET LOCAL ROLE service_role;

INSERT INTO public.products (id, supermarket_id, name, sku, is_active)
VALUES (990101, 990001, 'Ledger fixture product', 'LEDGER-990101', true);

INSERT INTO public.csv_import_rows (
    import_id, supermarket_id, source_row_number, status,
    target_table, target_record_id, created_by
)
VALUES (
    990001, 990001, 2, 'committed',
    'products', 990101, '99000000-0000-0000-0000-000000000001'
);

INSERT INTO public.csv_import_rows (
    import_id, supermarket_id, source_row_number, status,
    error_code, created_by
)
VALUES (
    990001, 990001, 3, 'rejected',
    'INVALID_PRODUCT_ROW', '99000000-0000-0000-0000-000000000001'
);

INSERT INTO public.csv_import_rows (
    import_id, supermarket_id, source_row_number, status, created_by
)
VALUES (
    990001, 990001, 4, 'pending',
    '99000000-0000-0000-0000-000000000001'
);

SELECT is(
    (SELECT count(*) FROM public.csv_import_rows WHERE import_id = 990001),
    3::bigint,
    'El ledger conserva filas committed, rejected y pending'
);

SELECT is(
    (SELECT target_table FROM public.csv_import_rows
      WHERE import_id = 990001 AND source_row_number = 2),
    'products',
    'Una fila committed identifica su tabla destino'
);

SELECT is(
    (SELECT error_code FROM public.csv_import_rows
      WHERE import_id = 990001 AND source_row_number = 3),
    'INVALID_PRODUCT_ROW',
    'Una fila rechazada conserva un código de error sanitizado'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status, created_by
    ) VALUES (
        990001, 990001, 1, 'pending',
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23514', NULL,
    'El número de fila debe incluir una fila de datos CSV'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status,
        target_table, target_record_id, created_by
    ) VALUES (
        990001, 990001, 5, 'committed', NULL, NULL,
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23514', NULL,
    'Una fila committed exige destino verificable'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status,
        error_code, created_by
    ) VALUES (
        990001, 990001, 6, 'rejected', NULL,
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23514', NULL,
    'Una fila rejected exige un código de error'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status,
        error_code, created_by
    ) VALUES (
        990001, 990001, 7, 'unknown', 'Error con texto libre',
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23514', NULL,
    'Los códigos de error no aceptan texto libre'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status,
        target_table, target_record_id, created_by
    ) VALUES (
        990001, 990001, 8, 'committed', 'auth.users', 1,
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23514', NULL,
    'La tabla destino debe pertenecer a la lista permitida'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status, created_by
    ) VALUES (
        990001, 990002, 9, 'pending',
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23503', NULL,
    'La fila no puede cruzar la sucursal de su importación'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status,
        row_fingerprint, fingerprint_key_version, created_by
    ) VALUES (
        990001, 990001, 10, 'pending', repeat('a', 64), NULL,
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23514', NULL,
    'El fingerprint requiere versión de clave'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status,
        fingerprint_key_version, created_by
    ) VALUES (
        990001, 990001, 12, 'pending', 1,
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23514', NULL,
    'La versión de clave no puede existir sin fingerprint'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status,
        row_fingerprint, fingerprint_key_version, created_by
    ) VALUES (
        990001, 990001, 14, 'pending', repeat('g', 64), 1,
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23514', NULL,
    'El fingerprint solo acepta caracteres hexadecimales minúsculos'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status,
        target_table, target_record_id, created_by
    ) VALUES (
        990001, 990001, 13, 'committed', 'products', 0,
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23514', NULL,
    'El ID destino committed debe ser positivo'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status, created_by
    ) VALUES (
        990001, 990001, 2, 'pending',
        '99000000-0000-0000-0000-000000000001'
    )$q$,
    '23505', NULL,
    'Una importación no puede registrar dos veces la misma fila fuente'
);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '99000000-0000-0000-0000-000000000002', true);

SELECT is(
    (SELECT count(*) FROM public.csv_import_rows),
    0::bigint,
    'Un tenant distinto no puede leer filas de importación ajenas'
);

SELECT throws_ok(
    $q$INSERT INTO public.csv_import_rows (
        import_id, supermarket_id, source_row_number, status, created_by
    ) VALUES (
        990001, 990001, 11, 'pending',
        '99000000-0000-0000-0000-000000000002'
    )$q$,
    '42501', NULL,
    'Authenticated no puede insertar filas directamente'
);

SELECT * FROM finish();
ROLLBACK;
