BEGIN;
SELECT plan(8);

INSERT INTO auth.users(id,email)
VALUES ('99700000-0000-0000-0000-000000000001','hmac-import.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (997001,'HMAC Import Tenant','hmac-import-tenant',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('99700000-0000-0000-0000-000000000001','HMAC Import Owner','owner',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 997001,'99700000-0000-0000-0000-000000000001'::uuid,r.id,true
FROM public.roles r WHERE r.organization_id=997001 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES (997001,997001,'HMAC Import Branch','hmac-import-branch',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99700000-0000-0000-0000-000000000001',true);

INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES (997001,997001,auth.uid(),'hmac-a.csv','products','processing',0,0);

SELECT lives_ok($$SELECT private.pri_import_product_with_provenance(
  997001,997001,2,'Arroz de prueba',NULL,NULL,'Marca','Abarrotes','unidad'
)$$,'El RPC de productos genera fingerprint HMAC automáticamente');
SELECT lives_ok($$SELECT private.pri_import_product_with_provenance(
  997001,997001,3,'Arroz de prueba',NULL,NULL,'Marca','Abarrotes','unidad'
)$$,'Las ocurrencias idénticas se conservan como filas distintas');

SELECT ok(
  (SELECT row_fingerprint ~ '^[0-9a-f]{64}$'
      AND fingerprint_key_version=1
   FROM public.csv_import_rows
   WHERE import_id=997001 AND source_row_number=2),
  'Cada fila committed tiene un HMAC hexadecimal de 256 bits y versión'
);
SELECT is(
  (SELECT fingerprint_occurrence FROM public.csv_import_rows
   WHERE import_id=997001 AND source_row_number=2),
  1,
  'La primera ocurrencia queda numerada como uno'
);
SELECT is(
  (SELECT fingerprint_occurrence FROM public.csv_import_rows
   WHERE import_id=997001 AND source_row_number=3),
  2,
  'Una fila idéntica posterior recibe la siguiente ocurrencia'
);

INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES (997002,997001,auth.uid(),'hmac-b.csv','products','processing',0,0);
SELECT lives_ok($$SELECT private.pri_import_product_with_provenance(
  997002,997001,2,'Arroz de prueba',NULL,NULL,'Marca','Abarrotes','unidad'
)$$,'Una importación posterior puede registrar la misma fila normalizada');

SELECT is(
  (SELECT row_fingerprint FROM public.csv_import_rows
   WHERE import_id=997002 AND source_row_number=2),
  (SELECT row_fingerprint FROM public.csv_import_rows
   WHERE import_id=997001 AND source_row_number=2),
  'El mismo contenido en la misma sucursal produce el mismo fingerprint entre importaciones'
);

SELECT ok(
  NOT has_function_privilege('authenticated',
      'private.pri_import_row_hmac(bigint,text,jsonb)','EXECUTE')
  AND NOT has_function_privilege('anon',
      'private.pri_import_row_hmac(bigint,text,jsonb)','EXECUTE')
  AND NOT has_table_privilege(
      'authenticated',
      (SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
       WHERE n.nspname='vault' AND c.relname='secrets'),
      'SELECT')
  AND NOT has_table_privilege(
      'authenticated',
      (SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
       WHERE n.nspname='vault' AND c.relname='decrypted_secrets'),
      'SELECT'),
  'La clave Vault y la función HMAC no son accesibles para clientes'
);

SELECT * FROM finish();
ROLLBACK;
