BEGIN;
SELECT plan(9);

INSERT INTO auth.users(id,email)
VALUES ('99700000-0000-0000-0000-000000000051','recovery-finalize.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (997051,'Recovery Finalize Tenant','recovery-finalize-tenant',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('99700000-0000-0000-0000-000000000051','Recovery Finalize Owner','owner',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 997051,'99700000-0000-0000-0000-000000000051'::uuid,r.id,true
FROM public.roles r WHERE r.organization_id=997051 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES (997051,997051,'Recovery Finalize Branch','recovery-finalize-branch',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99700000-0000-0000-0000-000000000051',true);

INSERT INTO public.csv_imports(
    id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed
)
VALUES (997051,997051,auth.uid(),'original.csv','products','processing',1,1);

SELECT lives_ok($$SELECT private.pri_import_product_with_provenance(
    997051,997051,2,'Committed source product',NULL,NULL,'Brand','Food','unit'
)$$,'Original import commits one row with HMAC provenance');

SELECT lives_ok($$SELECT public.pri_record_import_row_outcomes(
    997051,997051,
    '[{"source_row_number":3,"status":"rejected","error_code":"VALIDATION_ERROR"}]'::jsonb
)$$,'Original import records one rejected row');

RESET ROLE;
SET LOCAL ROLE service_role;
UPDATE public.csv_imports SET status='partial'
 WHERE id=997051 AND supermarket_id=997051;

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99700000-0000-0000-0000-000000000051',true);

SELECT lives_ok($$SELECT public.pri_claim_csv_import_recovery(997051::bigint,997051::bigint,'recovery.csv','{"original_import_id":997051,"branch_id":997051,"import_type":"products","expected_rows":[2,3],"candidates":[{"source_row_numbers":[2],"payload":{"name":"Committed source product","sku":null,"barcode":null,"brand":"Brand","category":"Food","unit":"unit"}}],"validation_errors":[]}'::jsonb
)$$,'Claims child recovery attempt');

SELECT lives_ok($$SELECT public.pri_match_csv_import_recovery_rows(
    (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
      WHERE original_import_id=997051),
    997051,
    '[{"source_row_numbers":[2],"payload":{
      "name":"Committed source product","sku":null,"barcode":null,
      "brand":"Brand","category":"Food","unit":"unit"
    }}]'::jsonb
)$$,'Matches already committed source row without replay');

SELECT lives_ok($$SELECT public.pri_record_import_row_outcomes(
    (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
      WHERE original_import_id=997051),
    997051,
    '[{"source_row_number":3,"status":"unknown","error_code":"UNKNOWN_RPC_OUTCOME"}]'::jsonb
)$$,'Persists unknown outcome in child recovery ledger');

SELECT is(
    public.pri_finalize_csv_import_recovery(
        (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
          WHERE original_import_id=997051),
        997051,
        ARRAY[2,3]
    )->>'status',
    'processing',
    'Unknown row prevents successful finalization'
);

SELECT is(
    (SELECT status FROM public.csv_import_recovery_attempts
      WHERE original_import_id=997051),
    'unknown',
    'Attempt remains active and marked unknown'
);

SELECT is(
    (SELECT status FROM public.csv_imports
      WHERE id=(SELECT recovery_import_id FROM public.csv_import_recovery_attempts
                 WHERE original_import_id=997051)),
    'processing',
    'Child import is not marked completed while an outcome is unknown'
);

SELECT throws_ok($$SELECT public.pri_finalize_csv_import_recovery(
    (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
      WHERE original_import_id=997051),
    997051,
    ARRAY[2,2]
)$$,'22023',NULL,'Duplicate expected source rows are rejected');

SELECT * FROM finish();
ROLLBACK;
