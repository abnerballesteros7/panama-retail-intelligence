BEGIN;
SELECT plan(18);

INSERT INTO auth.users(id,email)
VALUES ('99400000-0000-0000-0000-000000000001','sales-row.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (994001,'Sales Row Tenant','sales-row-tenant',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('99400000-0000-0000-0000-000000000001','Sales Row Owner','owner',true);
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 994001,'99400000-0000-0000-0000-000000000001'::uuid,r.id,true
FROM public.roles r WHERE r.organization_id=994001 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES (994001,994001,'Sales Row Branch','sales-row-branch',true);
INSERT INTO public.products(id,supermarket_id,name,sku,is_active)
VALUES
 (994101,994001,'Arroz','SALE-001',true),
 (994102,994001,'Leche','SALE-002',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99400000-0000-0000-0000-000000000001',true);
INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES (994001,994001,auth.uid(),'pos.csv','individual_sales','processing',0,0);

SELECT ok(has_function_privilege('authenticated','private.pri_import_sale_with_provenance(bigint,bigint,text,timestamp with time zone,text,jsonb)','EXECUTE'),'Authenticated puede ejecutar RPC POS');
SELECT ok(NOT has_function_privilege('anon','private.pri_import_sale_with_provenance(bigint,bigint,text,timestamp with time zone,text,jsonb)','EXECUTE'),'Anon no puede ejecutar RPC POS');

SELECT lives_ok($$SELECT private.pri_import_sale_with_provenance(
  994001,994001,'POS-994-001','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994101,"quantity":2,"unit_price":3.50,"discount":1.00,"source_row_number":2},
    {"product_id":994102,"quantity":1,"unit_price":4.00,"discount":0,"source_row_number":3}]'::jsonb
)$$,'Guarda ticket, líneas y procedencia atómicamente');
SELECT is((SELECT count(*) FROM public.sales WHERE supermarket_id=994001 AND external_id='POS-994-001'),1::bigint,'Crea un solo ticket');
SELECT is((SELECT count(*) FROM public.sale_items si JOIN public.sales s ON s.id=si.sale_id WHERE s.external_id='POS-994-001'),2::bigint,'Guarda todas las líneas');
SELECT is((SELECT total_amount FROM public.sales WHERE external_id='POS-994-001'),10.00::numeric,'Calcula el total con descuentos');
SELECT is((SELECT count(*) FROM public.csv_import_rows WHERE import_id=994001 AND status='committed'),2::bigint,'Registra procedencia para cada fila del ticket');
SELECT is((SELECT count(*) FROM public.csv_import_rows r JOIN public.sales s ON s.id=r.target_record_id WHERE r.import_id=994001 AND r.target_table='sales' AND s.external_id='POS-994-001'),2::bigint,'Cada fila del ledger apunta al ticket correcto');
SELECT ok((SELECT count(*)=2 AND count(DISTINCT row_fingerprint)=1
  AND bool_and(row_fingerprint ~ '^[0-9a-f]{64}

SELECT is((private.pri_import_sale_with_provenance(
  994001,994001,'POS-994-001','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994101,"quantity":2,"unit_price":3.50,"discount":1.00,"source_row_number":2},
    {"product_id":994102,"quantity":1,"unit_price":4.00,"discount":0,"source_row_number":3}]'::jsonb
)->>'duplicate')::boolean,true,'Reintento del mismo import se reconoce como duplicado');
SELECT is((SELECT count(*) FROM public.sale_items si JOIN public.sales s ON s.id=si.sale_id WHERE s.external_id='POS-994-001'),2::bigint,'Reintento no duplica líneas');

INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES (994002,994001,auth.uid(),'pos-retry.csv','individual_sales','processing',0,0);
SELECT is((private.pri_import_sale_with_provenance(
  994002,994001,'POS-994-001','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994101,"quantity":2,"unit_price":3.50,"discount":1.00,"source_row_number":2},
    {"product_id":994102,"quantity":1,"unit_price":4.00,"discount":0,"source_row_number":3}]'::jsonb
)->>'duplicate')::boolean,true,'Importación nueva reconoce ticket idéntico sin duplicarlo');
SELECT is((SELECT count(*) FROM public.csv_import_rows WHERE import_id=994002 AND target_record_id=(SELECT id FROM public.sales WHERE external_id='POS-994-001')),2::bigint,'Importación nueva registra sus filas contra ticket existente');

SELECT throws_ok($$SELECT private.pri_import_sale_with_provenance(
  994002,994001,'POS-994-001','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994101,"quantity":7,"unit_price":3.50,"discount":1.00,"source_row_number":4}]'::jsonb
)$$,'23505',NULL,'Rechaza mismo ID externo con contenido diferente');
SELECT throws_ok($$SELECT private.pri_import_sale_with_provenance(
  994002,994001,'POS-BAD-ROW','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994101,"quantity":1,"unit_price":3.50,"source_row_number":5},
    {"product_id":994102,"quantity":1,"unit_price":4.00,"source_row_number":5}]'::jsonb
)$$,'22023',NULL,'Rechaza números de fila repetidos');
SELECT throws_ok($$SELECT private.pri_import_sale_with_provenance(
  994002,994001,'POS-FOREIGN','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994999,"quantity":1,"unit_price":1,"source_row_number":6}]'::jsonb
)$$,'23503',NULL,'Rechaza producto fuera de sucursal');

SELECT * FROM finish();
ROLLBACK;
)
  AND bool_and(fingerprint_key_version=1)
  FROM public.csv_import_rows WHERE import_id=994001 AND target_table='sales'),
  'Todas las líneas del ticket comparten un HMAC del ticket completo');
SELECT is((SELECT count(DISTINCT fingerprint_occurrence) FROM public.csv_import_rows
  WHERE import_id=994001 AND target_table='sales'),1::bigint,
  'Las líneas del mismo ticket comparten una ocurrencia');
SELECT is((SELECT count(DISTINCT row_fingerprint) FROM public.csv_import_rows
  WHERE import_id=994002 AND target_table='sales'),1::bigint,
  'Una importación posterior del mismo ticket produce la misma huella');

SELECT is((private.pri_import_sale_with_provenance(
  994001,994001,'POS-994-001','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994101,"quantity":2,"unit_price":3.50,"discount":1.00,"source_row_number":2},
    {"product_id":994102,"quantity":1,"unit_price":4.00,"discount":0,"source_row_number":3}]'::jsonb
)->>'duplicate')::boolean,true,'Reintento del mismo import se reconoce como duplicado');
SELECT is((SELECT count(*) FROM public.sale_items si JOIN public.sales s ON s.id=si.sale_id WHERE s.external_id='POS-994-001'),2::bigint,'Reintento no duplica líneas');

INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES (994002,994001,auth.uid(),'pos-retry.csv','individual_sales','processing',0,0);
SELECT is((private.pri_import_sale_with_provenance(
  994002,994001,'POS-994-001','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994101,"quantity":2,"unit_price":3.50,"discount":1.00,"source_row_number":2},
    {"product_id":994102,"quantity":1,"unit_price":4.00,"discount":0,"source_row_number":3}]'::jsonb
)->>'duplicate')::boolean,true,'Importación nueva reconoce ticket idéntico sin duplicarlo');
SELECT is((SELECT count(*) FROM public.csv_import_rows WHERE import_id=994002 AND target_record_id=(SELECT id FROM public.sales WHERE external_id='POS-994-001')),2::bigint,'Importación nueva registra sus filas contra ticket existente');

SELECT throws_ok($$SELECT private.pri_import_sale_with_provenance(
  994002,994001,'POS-994-001','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994101,"quantity":7,"unit_price":3.50,"discount":1.00,"source_row_number":4}]'::jsonb
)$$,'23505',NULL,'Rechaza mismo ID externo con contenido diferente');
SELECT throws_ok($$SELECT private.pri_import_sale_with_provenance(
  994002,994001,'POS-BAD-ROW','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994101,"quantity":1,"unit_price":3.50,"source_row_number":5},
    {"product_id":994102,"quantity":1,"unit_price":4.00,"source_row_number":5}]'::jsonb
)$$,'22023',NULL,'Rechaza números de fila repetidos');
SELECT throws_ok($$SELECT private.pri_import_sale_with_provenance(
  994002,994001,'POS-FOREIGN','2026-12-01T10:00:00-05:00','csv',
  '[{"product_id":994999,"quantity":1,"unit_price":1,"source_row_number":6}]'::jsonb
)$$,'23503',NULL,'Rechaza producto fuera de sucursal');

SELECT * FROM finish();
ROLLBACK;
