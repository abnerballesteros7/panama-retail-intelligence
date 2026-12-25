CREATE EXTENSION IF NOT EXISTS dblink;

-- The test runs as authenticated after setup. Keep these grants confined to
-- the disposable CI database so the concurrency harness can use dblink.
GRANT EXECUTE ON FUNCTION dblink_send_query(text, text) TO authenticated;
GRANT EXECUTE ON FUNCTION dblink_is_busy(text) TO authenticated;
GRANT EXECUTE ON FUNCTION dblink_get_result(text, boolean) TO authenticated;
GRANT EXECUTE ON FUNCTION dblink_disconnect(text) TO authenticated;

INSERT INTO auth.users(id,email)
VALUES ('98400000-0000-0000-0000-000000000001','inventory-concurrency.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (984001,'Inventory Concurrency Tenant','inventory-concurrency-tenant',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('98400000-0000-0000-0000-000000000001','Inventory Concurrency Owner','owner',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 984001,'98400000-0000-0000-0000-000000000001'::uuid,r.id,true
FROM public.roles r WHERE r.organization_id=984001 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES (984001,984001,'Inventory Concurrency Branch','inventory-concurrency-branch',true);
INSERT INTO public.products(id,supermarket_id,sku,name,is_active)
VALUES
 (984101,984001,'IC-1','Inventory Concurrency Product 1',true),
 (984102,984001,'IC-2','Inventory Concurrency Product 2',true);

SELECT plan(13);

SET ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','98400000-0000-0000-0000-000000000001',false);
INSERT INTO public.csv_imports(
 id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed
) VALUES (
 984001,984001,auth.uid(),'inventory-concurrency-original.csv','inventory','processing',1,1
);

SELECT lives_ok($$SELECT public.pri_capture_csv_inventory_baseline(
  984001,984001,ARRAY[984101,984102]::bigint[]
)$$,'Captura baseline para los productos antes de importar');

SELECT lives_ok($$SELECT public.pri_import_inventory_snapshot(
  984001,984001,984101,10,0,2
)$$,'Confirma una fila original para habilitar recuperación');

SELECT lives_ok($$SELECT public.pri_record_import_row_outcomes(
  984001,984001,
  '[{"source_row_number":3,"status":"rejected","error_code":"VALIDATION_ERROR"}]'::jsonb
)$$,'Registra fila rechazada en el original');

RESET ROLE;
SET ROLE service_role;
UPDATE public.csv_imports SET status='partial'
 WHERE id=984001 AND supermarket_id=984001;
RESET ROLE;

SET ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','98400000-0000-0000-0000-000000000001',false);

SELECT lives_ok($$SELECT public.pri_claim_csv_import_recovery(984001::bigint,984001::bigint,'inventory-concurrency-corrected.csv','{"original_import_id":984001,"branch_id":984001,"import_type":"inventory","expected_rows":[8,9],"candidates":[{"source_row_numbers":[8],"payload":{"product_id":984101,"stock_quantity":10,"minimum_stock":0}},{"source_row_numbers":[9],"payload":{"product_id":984102,"stock_quantity":5,"minimum_stock":0}}],"validation_errors":[]}'::jsonb
)$$,'Reclama el intento hijo de recuperación');

SELECT lives_ok($$SELECT public.pri_match_csv_import_recovery_rows(
  (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
    WHERE original_import_id=984001),
  984001,
  '[
    {"source_row_numbers":[8],"payload":{"product_id":984101,"stock_quantity":10,"minimum_stock":0}},
    {"source_row_numbers":[9],"payload":{"product_id":984102,"stock_quantity":5,"minimum_stock":0}}
  ]'::jsonb
)$$,'El cotejo registra la fila original y habilita replay del segundo producto');

SELECT is((
 SELECT public.pri_match_csv_import_recovery_rows(
   a.recovery_import_id,984001,
   '[
     {"source_row_numbers":[8],"payload":{"product_id":984101,"stock_quantity":10,"minimum_stock":0}},
     {"source_row_numbers":[9],"payload":{"product_id":984102,"stock_quantity":5,"minimum_stock":0}}
   ]'::jsonb
 )->'replay_rows'
 FROM public.csv_import_recovery_attempts a
 WHERE a.original_import_id=984001
),'[9]'::jsonb,'El producto 2 queda pendiente para replay antes de la carrera');

RESET ROLE;

SELECT lives_ok($q$SELECT dblink_connect(
  'pri_inventory_concurrency',
  'dbname=' || current_database() || ' user=postgres'
)$q$,'Abre una segunda sesión PostgreSQL independiente');

SELECT lives_ok($$SELECT dblink_exec(
  'pri_inventory_concurrency',
  'SET request.jwt.claim.sub TO ''98400000-0000-0000-0000-000000000001'''
)$$,'La segunda sesión usa la misma identidad autenticada de prueba');

BEGIN;
SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','98400000-0000-0000-0000-000000000001',true);

INSERT INTO public.inventory_movements(
 supermarket_id,product_id,movement_type,quantity_delta,reason,reference,created_by
) VALUES (
 984001,984102,'adjustment',1,'Ajuste manual concurrente','Concurrent test',auth.uid()
);

SELECT is(dblink_send_query(
 'pri_inventory_concurrency',
 pg_catalog.format(
  'SELECT public.pri_import_inventory_snapshot(%s,984001,984102,5,0,9)',
  (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
    WHERE original_import_id=984001)
 )
),1,'La segunda sesión inicia el replay mientras el movimiento manual conserva el lock');

SELECT pg_catalog.pg_sleep(0.2);
SELECT is(dblink_is_busy('pri_inventory_concurrency'),1,
 'El replay remoto espera el bloqueo de la fila de inventario');

COMMIT;
RESET ROLE;

SELECT is((
 SELECT count(*) FROM dblink_get_result('pri_inventory_concurrency',false) AS result(payload jsonb)
),0::bigint,'Al liberar el lock, el replay detecta la versión posterior y falla cerrado');

SELECT is((
 SELECT stock_quantity FROM public.inventory
 WHERE supermarket_id=984001 AND product_id=984102
),1::numeric,'El movimiento manual concurrente conserva el saldo correcto');

SELECT is((
 SELECT count(*) FROM public.csv_import_rows
 WHERE import_id=(SELECT recovery_import_id
                    FROM public.csv_import_recovery_attempts
                   WHERE original_import_id=984001)
   AND source_row_number=9
),0::bigint,'El replay bloqueado no crea una fila comprometida ni duplica movimientos');

SELECT dblink_disconnect('pri_inventory_concurrency');
SELECT * FROM finish();
