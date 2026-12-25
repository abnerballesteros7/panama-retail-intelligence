BEGIN;
SELECT plan(7);

INSERT INTO auth.users(id,email)
VALUES ('99106000-0000-0000-0000-000000000001','barcode.owner@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (991060, 'Barcode Tenant', 'barcode-tenant', true, 'free');
INSERT INTO public.profiles(id,full_name,role,is_active)
VALUES ('99106000-0000-0000-0000-000000000001','Barcode Owner','owner',true) ON CONFLICT (id) DO UPDATE SET full_name = EXCLUDED.full_name, role = EXCLUDED.role, is_active = EXCLUDED.is_active;
INSERT INTO public.organization_members(organization_id,user_id,role_id,is_active)
SELECT 991060,'99106000-0000-0000-0000-000000000001'::uuid,r.id,true
FROM public.roles r
WHERE r.organization_id=991060 AND r.slug='owner';
INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES
 (991061,991060,'Barcode Branch A','barcode-branch-a',true),
 (991062,991060,'Barcode Branch B','barcode-branch-b',true);

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','99106000-0000-0000-0000-000000000001',true);

INSERT INTO public.csv_imports(id,supermarket_id,uploaded_by,file_name,import_type,status,rows_processed,rows_failed)
VALUES
 (991061,991061,auth.uid(),'branch-a.csv','products','processing',0,0),
 (991062,991062,auth.uid(),'branch-b.csv','products','processing',0,0);

SELECT ok(
    to_regclass('public.products_branch_barcode_normalized_uidx') IS NOT NULL,
    'El índice único por sucursal existe'
);
SELECT lives_ok(
    $$SELECT private.pri_import_product_with_provenance(
        991061,991061,2,'Producto con código','SKU-A','AbC 123',NULL,NULL,NULL
    )$$,
    'Acepta el primer código normalizado en la sucursal'
);
SELECT throws_ok(
    $$SELECT private.pri_import_product_with_provenance(
        991061,991061,3,'Duplicado','SKU-B','abc123',NULL,NULL,NULL
    )$$,
    '23505', NULL,
    'Rechaza duplicado normalizado en la misma sucursal'
);
SELECT lives_ok(
    $$SELECT private.pri_import_product_with_provenance(
        991062,991062,2,'Mismo código en otra sucursal','SKU-C','ABC123',NULL,NULL,NULL
    )$$,
    'Permite el mismo código en otra sucursal'
);
SELECT lives_ok(
    $$SELECT private.pri_import_product_with_provenance(
        991061,991061,4,'Sin código uno','SKU-D','   ',NULL,NULL,NULL
    )$$,
    'Permite código vacío o compuesto por espacios'
);
SELECT lives_ok(
    $$SELECT private.pri_import_product_with_provenance(
        991061,991061,5,'Sin código dos','SKU-E','',NULL,NULL,NULL
    )$$,
    'Permite múltiples códigos vacíos en la misma sucursal'
);

RESET ROLE;
SELECT throws_ok(
    $$
    UPDATE public.products
       SET barcode = 'abc123'
     WHERE supermarket_id = 991061
       AND sku = 'SKU-D'
    $$,
    '23505', NULL,
    'El índice también bloquea duplicados por escrituras directas o actualizaciones'
);

SELECT * FROM finish();
ROLLBACK;
