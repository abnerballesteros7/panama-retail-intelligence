BEGIN;
SELECT plan(18);

INSERT INTO auth.users(id,email)
VALUES ('99800000-0000-0000-0000-000000000002','recovery-match.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (998002,'Recovery Match Tenant','recovery-match-tenant',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('99800000-0000-0000-0000-000000000002','Recovery Match Owner','owner',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 998002,'99800000-0000-0000-0000-000000000002'::uuid,r.id,true
FROM public.roles r WHERE r.organization_id=998002 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES (998002,998002,'Recovery Match Branch','recovery-match-branch',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99800000-0000-0000-0000-000000000002',true);

INSERT INTO public.csv_imports(
    id,supermarket_id,uploaded_by,file_name,import_type,status,
    rows_processed,rows_failed
)
VALUES (998002,998002,auth.uid(),'original.csv','products','processing',1,1);

SELECT lives_ok($$SELECT private.pri_import_product_with_provenance(
    998002,998002,2,'Recovery match product',NULL,NULL,'Brand','Food','unit'
)$$,'La fila original guarda procedencia HMAC');

SELECT lives_ok($$SELECT public.pri_record_import_row_outcomes(
    998002,998002,
    '[{"source_row_number":3,"status":"rejected","error_code":"VALIDATION_ERROR"}]'::jsonb
)$$,'El original conserva una fila rechazada durable');

RESET ROLE;
SET LOCAL ROLE service_role;
UPDATE public.csv_imports SET status='partial'
 WHERE id=998002 AND supermarket_id=998002;

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99800000-0000-0000-0000-000000000002',true);

SELECT is(
    public.pri_claim_csv_import_recovery(998002::bigint,998002::bigint,'recovery.csv',jsonb_build_object('original_import_id',998002,'branch_id',998002,'import_type','products','expected_rows',jsonb_build_array(8,9),'candidates','[
 {"source_row_numbers":[8],"payload":{"name":"Recovery match product","sku":null,"barcode":null,"brand":"Brand","category":"Food","unit":"unit"}},
 {"source_row_numbers":[9],"payload":{"name":"New recovery product","sku":null,"barcode":null,"brand":"Brand","category":"Food","unit":"unit"}}
]'::jsonb,'validation_errors','[]'::jsonb))->>'status',
    'processing',
    'Se reserva un intento de recuperación de forma atómica'
);

SELECT lives_ok($$SELECT public.pri_match_csv_import_recovery_rows(
    (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
      WHERE original_import_id=998002),
    998002,
    '[
      {"source_row_numbers":[8],"payload":{
        "name":"Recovery match product","sku":null,"barcode":null,
        "brand":"Brand","category":"Food","unit":"unit"
      }},
      {"source_row_numbers":[9],"payload":{
        "name":"New recovery product","sku":null,"barcode":null,
        "brand":"Brand","category":"Food","unit":"unit"
      }}
    ]'::jsonb
)$$,'El cotejo HMAC server-side acepta candidatos reordenados');

SELECT is(
    (SELECT public.pri_match_csv_import_recovery_rows(
        a.recovery_import_id,998002,
        '[
          {"source_row_numbers":[8],"payload":{
            "name":"Recovery match product","sku":null,"barcode":null,
            "brand":"Brand","category":"Food","unit":"unit"
          }},
          {"source_row_numbers":[9],"payload":{
            "name":"New recovery product","sku":null,"barcode":null,
            "brand":"Brand","category":"Food","unit":"unit"
          }}
        ]'::jsonb
    )->'matched_rows'
     FROM public.csv_import_recovery_attempts a
     WHERE a.original_import_id=998002),
    '[8]'::jsonb,
    'El resultado devuelve solo el número de fila coincidente, no el HMAC'
);

SELECT is(
    (SELECT public.pri_match_csv_import_recovery_rows(
        a.recovery_import_id,998002,
        '[
          {"source_row_numbers":[8],"payload":{
            "name":"Recovery match product","sku":null,"barcode":null,
            "brand":"Brand","category":"Food","unit":"unit"
          }},
          {"source_row_numbers":[9],"payload":{
            "name":"New recovery product","sku":null,"barcode":null,
            "brand":"Brand","category":"Food","unit":"unit"
          }}
        ]'::jsonb
    )->'replay_rows'
     FROM public.csv_import_recovery_attempts a
     WHERE a.original_import_id=998002),
    '[9]'::jsonb,
    'El cotejo es idempotente y deja solo las filas nuevas para replay'
);

SELECT is(
    (SELECT count(*) FROM public.csv_import_rows r
     WHERE r.import_id=(SELECT recovery_import_id
                          FROM public.csv_import_recovery_attempts
                         WHERE original_import_id=998002)
       AND r.source_row_number=8
       AND r.status='committed'
       AND r.target_table='products'),
    1::bigint,
    'La fila coincidente queda registrada como procedencia en el hijo'
);

SELECT lives_ok($$SELECT public.pri_record_import_row_outcomes(
    (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
      WHERE original_import_id=998002),
    998002,
    '[{"source_row_number":9,"status":"rejected","error_code":"VALIDATION_ERROR"}]'::jsonb
)$$,'El resultado rechazado restante se guarda en el hijo');

SELECT is(
    public.pri_finalize_csv_import_recovery(
        (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
          WHERE original_import_id=998002),
        998002,
        ARRAY[8,9]
    )->>'status',
    'partial',
    'La finalización deriva estado parcial desde el ledger completo'
);

SELECT is(
    (SELECT status FROM public.csv_imports
     WHERE id=(SELECT recovery_import_id
                 FROM public.csv_import_recovery_attempts
                WHERE original_import_id=998002)),
    'partial',
    'La importación hija queda parcial con el estado calculado'
);

SELECT is(
    (SELECT status FROM public.csv_import_recovery_attempts
     WHERE original_import_id=998002),
    'partial',
    'El intento de recuperación se finaliza de forma durable'
);

SELECT is(
    public.pri_claim_csv_import_recovery(998002::bigint,998002::bigint,'recovery-retry.csv',
        jsonb_build_object('original_import_id',998002,'branch_id',998002,'import_type','products','expected_rows',jsonb_build_array(8,9),'candidates','[
 {"source_row_numbers":[8],"payload":{"name":"Recovery match product","sku":null,"barcode":null,"brand":"Brand","category":"Food","unit":"unit"}},
 {"source_row_numbers":[9],"payload":{"name":"New recovery product","sku":null,"barcode":null,"brand":"Brand","category":"Food","unit":"unit"}}
]'::jsonb,'validation_errors','[]'::jsonb)
    )->>'status',
    'partial',
    'Una respuesta perdida tras finalizar devuelve el resultado terminal durable'
);

SELECT is(
    (SELECT rows_processed FROM public.csv_imports
     WHERE id=(SELECT recovery_import_id
                 FROM public.csv_import_recovery_attempts
                WHERE original_import_id=998002)),
    1::integer,
    'El contador de guardadas procede del ledger'
);

SELECT is(
    (SELECT rows_failed FROM public.csv_imports
     WHERE id=(SELECT recovery_import_id
                 FROM public.csv_import_recovery_attempts
                WHERE original_import_id=998002)),
    1::integer,
    'El contador de rechazadas procede del ledger'
);

SELECT ok(
    has_function_privilege('authenticated',
      'public.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)','EXECUTE')
    AND has_function_privilege('authenticated',
      'public.pri_finalize_csv_import_recovery(bigint,bigint,integer[])','EXECUTE')
    AND NOT has_function_privilege('anon',
      'public.pri_match_csv_import_recovery_rows(bigint,bigint,jsonb)','EXECUTE')
    AND NOT has_function_privilege('anon',
      'public.pri_finalize_csv_import_recovery(bigint,bigint,integer[])','EXECUTE'),
    'Solo authenticated puede usar los wrappers y anon queda excluido'
);

SELECT is(
    public.pri_claim_csv_import_recovery(998002::bigint,998002::bigint,'new-corrected-recovery.csv',
        jsonb_build_object(
            'original_import_id',998002,
            'branch_id',998002,
            'import_type','products',
            'expected_rows',jsonb_build_array(8,9),
            'candidates','[
              {"source_row_numbers":[8],"payload":{
                "name":"Recovery match product","sku":null,"barcode":null,
                "brand":"Brand","category":"Food","unit":"unit"
              }},
              {"source_row_numbers":[9],"payload":{
                "name":"Different corrected product","sku":null,"barcode":null,
                "brand":"Brand","category":"Food","unit":"unit"
              }}
            ]'::jsonb,
            'validation_errors','[]'::jsonb
        )
    )->>'status',
    'processing',
    'Un payload corregido distinto puede iniciar un intento nuevo tras el cierre terminal'
);

SELECT is(
    (SELECT count(*) FROM public.csv_import_recovery_attempts
     WHERE original_import_id=998002),
    2::bigint,
    'El nuevo payload crea un segundo intento durable sin modificar el anterior'
);

SELECT is(
    (SELECT count(DISTINCT recovery_import_id)
     FROM public.csv_import_recovery_attempts
     WHERE original_import_id=998002),
    2::bigint,
    'Cada payload distinto tiene una importación hija independiente'
);

SELECT * FROM finish();
ROLLBACK;
