BEGIN;
SELECT plan(15);

INSERT INTO auth.users(id,email)
VALUES ('99300000-0000-0000-0000-000000000001','price-row.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (993001,'Price Row Tenant','price-row-tenant',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('99300000-0000-0000-0000-000000000001','Price Row Owner','owner',true)
ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 993001,'99300000-0000-0000-0000-000000000001'::uuid,r.id,true
FROM public.roles r WHERE r.organization_id=993001 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES (993001,993001,'Price Row Branch','price-row-branch',true);
INSERT INTO public.products(id,supermarket_id,name,sku,is_active)
VALUES (993101,993001,'Arroz','PRICE-001',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99300000-0000-0000-0000-000000000001',true);
INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES (993001,993001,auth.uid(),'prices.csv','prices','processing',0,0);

SELECT ok(has_function_privilege('authenticated','private.pri_import_price_with_provenance(bigint,bigint,bigint,numeric,text,integer)','EXECUTE'),'Authenticated puede ejecutar RPC');
SELECT ok(NOT has_function_privilege('anon','private.pri_import_price_with_provenance(bigint,bigint,bigint,numeric,text,integer)','EXECUTE'),'Anon no puede ejecutar RPC');
SELECT lives_ok($$SELECT private.pri_import_price_with_provenance(993001,993001,993101,2.50,'ERP export 2026-12-01',2)$$,'Inserta precio y procedencia en una transacción');
SELECT is((SELECT count(*) FROM public.price_history WHERE supermarket_id=993001 AND product_id=993101),1::bigint,'Se crea una observación de precio');
SELECT is((SELECT price FROM public.price_history WHERE supermarket_id=993001 AND product_id=993101),2.50::numeric,'Persiste el precio correcto');
SELECT is((SELECT source FROM public.price_history WHERE supermarket_id=993001 AND product_id=993101),'ERP export 2026-12-01','Persiste fuente declarada');
SELECT is((SELECT status FROM public.csv_import_rows WHERE import_id=993001 AND source_row_number=2),'committed','Fila queda committed');
SELECT is((SELECT target_table FROM public.csv_import_rows WHERE import_id=993001 AND source_row_number=2),'price_history','Ledger identifica destino');
SELECT is((SELECT target_record_id FROM public.csv_import_rows WHERE import_id=993001 AND source_row_number=2),(SELECT id FROM public.price_history WHERE supermarket_id=993001 AND product_id=993101),'Ledger apunta al precio exacto');
SELECT is((private.pri_import_price_with_provenance(993001,993001,993101,2.50,'ERP export 2026-12-01',2)->>'duplicate'),'true','Reintento devuelve resultado original');
SELECT is((SELECT count(*) FROM public.price_history WHERE supermarket_id=993001 AND product_id=993101),1::bigint,'Reintento no duplica observación');

INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES (993002,993001,auth.uid(),'prices-2.csv','prices','processing',0,0);
SELECT lives_ok($$SELECT private.pri_import_price_with_provenance(993002,993001,993101,2.75,'ERP export 2026-12-02',2)$$,'Permite nueva observación legítima del mismo SKU');
SELECT is((SELECT count(*) FROM public.price_history WHERE supermarket_id=993001 AND product_id=993101),2::bigint,'El historial conserva ambas observaciones');

SELECT throws_ok($$SELECT private.pri_import_price_with_provenance(993002,993001,993101,0,'CSV',3)$$,'22023',NULL,'Rechaza precio cero');
SELECT throws_ok($$SELECT private.pri_import_price_with_provenance(993002,993002,993101,3,'CSV',4)$$,'42501',NULL,'Rechaza import ID perteneciente a otro usuario o no creado');

SELECT * FROM finish();
ROLLBACK;
