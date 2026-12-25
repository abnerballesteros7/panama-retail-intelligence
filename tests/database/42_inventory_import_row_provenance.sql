BEGIN;
SELECT plan(15);

INSERT INTO auth.users(id,email)
VALUES ('99200000-0000-0000-0000-000000000001','inventory-row.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (992001,'Inventory Row Tenant','inventory-row-tenant',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('99200000-0000-0000-0000-000000000001','Inventory Row Owner','owner',true)
ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 992001,'99200000-0000-0000-0000-000000000001'::uuid,r.id,true
FROM public.roles r WHERE r.organization_id=992001 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES (992001,992001,'Inventory Row Branch','inventory-row-branch',true);
INSERT INTO public.products(id,supermarket_id,name,sku,is_active)
VALUES (992101,992001,'Arroz','INV-001',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99200000-0000-0000-0000-000000000001',true);
INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES (992001,992001,auth.uid(),'inventory.csv','inventory','processing',0,0);
SELECT public.pri_capture_csv_inventory_baseline(992001,992001,ARRAY[992101]::bigint[]);

SELECT ok(has_function_privilege('authenticated','private.pri_import_inventory_snapshot(bigint,bigint,bigint,numeric,numeric,integer)','EXECUTE'),'Authenticated puede ejecutar RPC');
SELECT ok(NOT has_function_privilege('anon','private.pri_import_inventory_snapshot(bigint,bigint,bigint,numeric,numeric,integer)','EXECUTE'),'Anon no puede ejecutar RPC');

SELECT lives_ok($$SELECT private.pri_import_inventory_snapshot(992001,992001,992101,12,3,2)$$,'Importa snapshot inicial');
SELECT is((SELECT stock_quantity FROM public.inventory WHERE supermarket_id=992001 AND product_id=992101),12::numeric,'Actualiza existencia inicial');
SELECT is((SELECT minimum_stock FROM public.inventory WHERE supermarket_id=992001 AND product_id=992101),3::numeric,'Actualiza mínimo');
SELECT is((SELECT count(*) FROM public.inventory_movements WHERE supermarket_id=992001 AND product_id=992101),1::bigint,'Registra movimiento de apertura/ajuste');
SELECT is((SELECT target_table FROM public.csv_import_rows WHERE import_id=992001 AND source_row_number=2),'inventory','Ledger identifica destino inventory');
SELECT is((SELECT target_record_id FROM public.csv_import_rows WHERE import_id=992001 AND source_row_number=2),(SELECT id FROM public.inventory WHERE supermarket_id=992001 AND product_id=992101),'Ledger referencia fila de inventario');

SELECT is((private.pri_import_inventory_snapshot(992001,992001,992101,12,3,2)->>'duplicate'),'true','Reintento devuelve resultado original como duplicate');
SELECT is((SELECT count(*) FROM public.inventory_movements WHERE supermarket_id=992001 AND product_id=992101),1::bigint,'Reintento no duplica movimientos');

INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES (992002,992001,auth.uid(),'inventory-2.csv','inventory','processing',0,0);
SELECT public.pri_capture_csv_inventory_baseline(992002,992001,ARRAY[992101]::bigint[]);
SELECT lives_ok($$SELECT private.pri_import_inventory_snapshot(992002,992001,992101,8,2,2)$$,'Importa snapshot posterior como ajuste');
SELECT is((SELECT stock_quantity FROM public.inventory WHERE supermarket_id=992001 AND product_id=992101),8::numeric,'Ajusta existencia al nuevo snapshot');
SELECT is((SELECT quantity_delta FROM public.inventory_movements WHERE supermarket_id=992001 AND product_id=992101 ORDER BY id DESC LIMIT 1),-4::numeric,'Registra delta contra saldo bloqueado');

SELECT throws_ok($$SELECT private.pri_import_inventory_snapshot(992002,992001,992101,-1,2,3)$$,'22023',NULL,'Rechaza saldo negativo');
SELECT throws_ok($$SELECT private.pri_import_inventory_snapshot(992002,992002,992101,5,1,4)$$,'42501',NULL,'Rechaza sucursal ajena');
SELECT * FROM finish();
ROLLBACK;
