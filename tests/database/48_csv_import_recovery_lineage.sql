BEGIN;
SELECT plan(13);

INSERT INTO auth.users(id,email)
VALUES ('99800000-0000-0000-0000-000000000001','recovery-lineage.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (998001,'Recovery Lineage Tenant','recovery-lineage-tenant',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('99800000-0000-0000-0000-000000000001','Recovery Lineage Owner','owner',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 998001,'99800000-0000-0000-0000-000000000001'::uuid,r.id,true
FROM public.roles r WHERE r.organization_id=998001 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES (998001,998001,'Recovery Lineage Branch','recovery-lineage-branch',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99800000-0000-0000-0000-000000000001',true);

INSERT INTO public.csv_imports(
    id,supermarket_id,uploaded_by,file_name,import_type,status,
    rows_processed,rows_failed
)
VALUES (998001,998001,auth.uid(),'original.csv','products','processing',1,1);

SELECT lives_ok($$SELECT private.pri_import_product_with_provenance(
    998001,998001,2,'Recovery committed product',NULL,NULL,'Brand','Food','unit'
)$$,'La fila original confirmada tiene procedencia HMAC');

SELECT lives_ok($$SELECT public.pri_record_import_row_outcomes(
    998001,998001,
    '[{"source_row_number":3,"status":"rejected","error_code":"VALIDATION_ERROR"}]'::jsonb
)$$,'La fila rechazada queda registrada antes de reclamar recuperación');

RESET ROLE;
SET LOCAL ROLE service_role;
UPDATE public.csv_imports SET status='partial' WHERE id=998001 AND supermarket_id=998001;

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99800000-0000-0000-0000-000000000001',true);

SELECT is(
    public.pri_claim_csv_import_recovery(998001::bigint,998001::bigint,'recovery.csv','{"original_import_id":998001,"branch_id":998001,"import_type":"products","expected_rows":[2,3],"candidates":[],"validation_errors":[]}'::jsonb)->>'status',
    'processing',
    'La reclamación crea un intento durable solo para importación parcial verificable'
);

SELECT is(
    (SELECT status FROM public.csv_import_recovery_attempts
     WHERE original_import_id=998001),
    'processing',
    'El intento queda reservado antes de iniciar el procesamiento'
);

SELECT is(
    public.pri_claim_csv_import_recovery(998001::bigint,998001::bigint,'renamed-recovery.csv',
        '{"original_import_id":998001,"branch_id":998001,"import_type":"products","expected_rows":[2,3],"candidates":[],"validation_errors":[]}'::jsonb
    )->>'recovery_import_id',
    (SELECT recovery_import_id::text FROM public.csv_import_recovery_attempts
     WHERE original_import_id=998001),
    'La misma clave devuelve el mismo intento aunque cambie el nombre del archivo'
);

SELECT is(
    (SELECT count(*) FROM public.csv_import_recovery_attempts
     WHERE original_import_id=998001),
    1::bigint,
    'Los reintentos idénticos no crean otro intento ni otra importación hija'
);

SELECT is(
    (SELECT supermarket_id FROM public.csv_imports
     WHERE id=(SELECT recovery_import_id FROM public.csv_import_recovery_attempts
               WHERE original_import_id=998001)),
    998001::bigint,
    'La importación hija permanece en la misma sucursal'
);

SELECT is(
    (SELECT import_type FROM public.csv_imports
     WHERE id=(SELECT recovery_import_id FROM public.csv_import_recovery_attempts
               WHERE original_import_id=998001)),
    'products',
    'La importación hija conserva el tipo original'
);

SELECT is(
    (SELECT status FROM public.csv_imports
     WHERE id=(SELECT recovery_import_id FROM public.csv_import_recovery_attempts
               WHERE original_import_id=998001)),
    'pending',
    'La importación hija queda pendiente y no ejecuta escrituras de negocio'
);

SELECT is(
    (SELECT file_hash FROM public.csv_imports
     WHERE id=(SELECT recovery_import_id FROM public.csv_import_recovery_attempts
               WHERE original_import_id=998001)),
    NULL::text,
    'La hija no reutiliza el hash de archivo exacto del original'
);

SELECT is(
    (SELECT count(*) FROM public.csv_import_rows
     WHERE import_id=(SELECT recovery_import_id FROM public.csv_import_recovery_attempts
                      WHERE original_import_id=998001)),
    0::bigint,
    'La reclamación no copia ni vuelve a escribir filas de negocio'
);

SELECT throws_ok(
    $$SELECT public.pri_claim_csv_import_recovery(998001::bigint,998001::bigint,'second-recovery.csv','{"original_import_id":998001,"branch_id":998001,"import_type":"products","expected_rows":[2,4],"candidates":[],"validation_errors":[]}'::jsonb)$$,
    '55000', NULL,
    'Una segunda reclamación simultánea del mismo original se bloquea'
);

SELECT ok(
    has_table_privilege('authenticated','public.csv_import_recovery_attempts','SELECT')
    AND NOT has_table_privilege('authenticated','public.csv_import_recovery_attempts','INSERT')
    AND NOT has_table_privilege('authenticated','public.csv_import_recovery_attempts','UPDATE')
    AND NOT has_table_privilege('authenticated','public.csv_import_recovery_attempts','DELETE')
    AND NOT has_function_privilege('anon',
      'public.pri_claim_csv_import_recovery(bigint,bigint,text,jsonb)','EXECUTE'),
    'El cliente solo puede leer su linaje autorizado y anon no puede reclamar'
);

SELECT * FROM finish();
ROLLBACK;
