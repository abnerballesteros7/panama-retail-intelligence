BEGIN;
SELECT plan(21);

INSERT INTO auth.users(id,email)
VALUES ('98300000-0000-0000-0000-000000000001','inventory-recovery.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (983001,'Inventory Recovery Tenant','inventory-recovery-tenant',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('98300000-0000-0000-0000-000000000001','Inventory Recovery Owner','owner',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 983001,'98300000-0000-0000-0000-000000000001'::uuid,r.id,true
FROM public.roles r WHERE r.organization_id=983001 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES
 (983001,983001,'Inventory Recovery Branch','inventory-recovery-branch',true),
 (983002,983001,'Inventory Recovery Other Branch','inventory-recovery-other-branch',true);
INSERT INTO public.products(id,supermarket_id,sku,name,is_active)
VALUES
 (983201,983002,'IR-OTHER','Inventory Recovery Other Branch Product',true),

 (983101,983001,'IR-1','Inventory Recovery Product 1',true),
 (983102,983001,'IR-2','Inventory Recovery Product 2',true),
 (983103,983001,'IR-3','Inventory Recovery Product 3',true),
 (983104,983001,'IR-4','Inventory Recovery Product 4',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','98300000-0000-0000-0000-000000000001',true);

INSERT INTO public.csv_imports(
 id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed
) VALUES (
 983001,983001,auth.uid(),'inventory-original.csv','inventory','processing',0,0
);

SELECT lives_ok($q$SELECT public.pri_capture_csv_inventory_baseline(
  983001,983001,ARRAY[983101,983102,983103,983104]::bigint[]
)$q$,'Captura baseline transaccional de todos los productos antes de escribir');

SELECT throws_ok($q$SELECT public.pri_capture_csv_inventory_baseline(
  983001,983001,ARRAY[983201]::bigint[]
)$q$,'23503',NULL,'Rechaza productos que pertenecen a otra sucursal');

SELECT lives_ok($$SELECT public.pri_import_inventory_snapshot(
  983001,983001,983101,10,0,2
)$$,'Aplica snapshot de inventario contra baseline');

SELECT lives_ok($$SELECT public.pri_import_inventory_snapshot(
  983001,983001,983102,0,0,3
)$$,'Acepta snapshot delta-cero sin fabricar un movimiento');

SELECT ok((
 SELECT inventory_movement_id IS NOT NULL
    AND inventory_post_version > inventory_baseline_version
 FROM public.csv_import_rows
 WHERE import_id=983001 AND source_row_number=2
),'El ledger conserva movimiento exacto y versión posterior');

SELECT ok((
 SELECT inventory_movement_id IS NULL
    AND inventory_post_version = inventory_baseline_version
 FROM public.csv_import_rows
 WHERE import_id=983001 AND source_row_number=3
),'Delta-cero conserva evidencia de versión aunque no exista movimiento');

SELECT is((
 SELECT count(*) FROM public.inventory_movements
 WHERE supermarket_id=983001 AND product_id=983101
),1::bigint,'La primera escritura crea exactamente un movimiento');

SELECT ok((
 SELECT csv_import_id=983001
    AND csv_source_row_number=2
    AND idempotency_key='csv-inventory:983001:2'
 FROM public.inventory_movements
 WHERE id=(SELECT inventory_movement_id FROM public.csv_import_rows
           WHERE import_id=983001 AND source_row_number=2)
),'El movimiento guarda import_id, source_row_number y clave idempotente determinista');

SELECT is((
 public.pri_import_inventory_snapshot(983001,983001,983101,10,0,2)->>'duplicate'
),'true','Reintentar tras perder respuesta devuelve la escritura original');

SELECT throws_ok($q$SELECT public.pri_import_inventory_snapshot(
  983001,983001,983101,11,0,2
)$q$,'55000',NULL,'La misma clave de fila no acepta un payload distinto');

SELECT throws_ok($q$INSERT INTO public.inventory_movements(
  supermarket_id,product_id,movement_type,quantity_delta,reason,reference,created_by,
  csv_import_id,csv_source_row_number,idempotency_key
) VALUES (
  983001,983101,'adjustment',1,'Spoofed CSV movement','spoof',auth.uid(),
  983001,99,'csv-inventory:983001:99'
)$q$,'42501',NULL,'Un cliente autenticado no puede falsificar procedencia CSV en movimientos manuales');

SELECT is((
 SELECT count(*) FROM public.inventory_movements
 WHERE supermarket_id=983001 AND product_id=983101
),1::bigint,'El reintento no duplica el movimiento');

SELECT lives_ok($$SELECT public.pri_record_import_row_outcomes(
  983001,983001,
  '[{"source_row_number":4,"status":"rejected","error_code":"VALIDATION_ERROR"}]'::jsonb
)$$,'Registra una fila rechazada para habilitar conciliación parcial');

RESET ROLE;
SET LOCAL ROLE service_role;
UPDATE public.csv_imports SET status='partial'
 WHERE id=983001 AND supermarket_id=983001;
RESET ROLE;

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','98300000-0000-0000-0000-000000000001',true);

SELECT lives_ok($$SELECT public.pri_claim_csv_import_recovery(983001::bigint,983001::bigint,'inventory-corrected.csv','{"original_import_id":983001,"branch_id":983001,"import_type":"inventory","expected_rows":[8,9,10],"candidates":[{"source_row_numbers":[8],"payload":{"product_id":983101,"stock_quantity":10,"minimum_stock":0}},{"source_row_numbers":[9],"payload":{"product_id":983103,"stock_quantity":5,"minimum_stock":0}},{"source_row_numbers":[10],"payload":{"product_id":983104,"stock_quantity":6,"minimum_stock":0}}],"validation_errors":[]}'::jsonb
)$$,'Reclama intento hijo de inventario');

SELECT lives_ok($$SELECT public.pri_match_csv_import_recovery_rows(
  (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
    WHERE original_import_id=983001),
  983001,
  '[
    {"source_row_numbers":[8],"payload":{"product_id":983101,"stock_quantity":10,"minimum_stock":0}},
    {"source_row_numbers":[9],"payload":{"product_id":983103,"stock_quantity":5,"minimum_stock":0}},
    {"source_row_numbers":[10],"payload":{"product_id":983104,"stock_quantity":6,"minimum_stock":0}}
  ]'::jsonb
)$$,'Coteja movimiento confirmado y comprueba baseline para filas pendientes');

SELECT is((
 SELECT public.pri_match_csv_import_recovery_rows(
   a.recovery_import_id,983001,
   '[
     {"source_row_numbers":[8],"payload":{"product_id":983101,"stock_quantity":10,"minimum_stock":0}},
     {"source_row_numbers":[9],"payload":{"product_id":983103,"stock_quantity":5,"minimum_stock":0}},
     {"source_row_numbers":[10],"payload":{"product_id":983104,"stock_quantity":6,"minimum_stock":0}}
   ]'::jsonb
 )->'matched_rows'
 FROM public.csv_import_recovery_attempts a
 WHERE a.original_import_id=983001
),'[8]'::jsonb,'Solo la fila con movimiento y versión intactos se marca como ya comprometida');

SELECT is((
 SELECT public.pri_match_csv_import_recovery_rows(
   a.recovery_import_id,983001,
   '[
     {"source_row_numbers":[8],"payload":{"product_id":983101,"stock_quantity":10,"minimum_stock":0}},
     {"source_row_numbers":[9],"payload":{"product_id":983103,"stock_quantity":5,"minimum_stock":0}},
     {"source_row_numbers":[10],"payload":{"product_id":983104,"stock_quantity":6,"minimum_stock":0}}
   ]'::jsonb
 )->'replay_rows'
 FROM public.csv_import_recovery_attempts a
 WHERE a.original_import_id=983001
),'[9, 10]'::jsonb,'Solo productos sin escritura previa y con baseline intacto quedan para replay');

UPDATE public.inventory SET minimum_stock=1
 WHERE supermarket_id=983001 AND product_id=983104;

SELECT lives_ok($$SELECT public.pri_import_inventory_snapshot(
  (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
    WHERE original_import_id=983001),
  983001,983103,5,0,9
)$$,'Replay permite escribir producto cuyo baseline sigue intacto');

SELECT throws_ok($$SELECT public.pri_import_inventory_snapshot(
  (SELECT recovery_import_id FROM public.csv_import_recovery_attempts
    WHERE original_import_id=983001),
  983001,983104,6,0,10
)$$,'55000',NULL,'Bloquea replay cuando cambia minimum_stock después del baseline');

RESET ROLE;
SET ROLE service_role;

SELECT throws_ok($$TRUNCATE TABLE public.inventory$$,'42501',NULL,
 'service_role no puede truncar inventory y saltarse el versionado por fila');
SELECT throws_ok($$TRUNCATE TABLE public.inventory_movements$$,'42501',NULL,
 'service_role no puede truncar inventory_movements y borrar la evidencia');

RESET ROLE;
SET ROLE authenticated;
SELECT * FROM finish();
ROLLBACK;
