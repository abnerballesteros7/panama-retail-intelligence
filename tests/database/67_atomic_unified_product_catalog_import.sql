BEGIN;

SELECT plan(7);

SELECT ok(
  to_regprocedure('public.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)') IS NOT NULL,
  'Public unified product import RPC exists'
);
SELECT ok(
  to_regprocedure('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)') IS NOT NULL,
  'Private atomic implementation exists'
);
SELECT ok(
  (SELECT prosecdef = false FROM pg_proc WHERE oid = to_regprocedure('public.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)')),
  'Public RPC is SECURITY INVOKER'
);
SELECT ok(
  (SELECT prosecdef = true FROM pg_proc WHERE oid = to_regprocedure('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)')),
  'Private implementation is SECURITY DEFINER'
);
SELECT ok(
  EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid='public.csv_import_rows'::regclass
      AND conname='csv_import_rows_inventory_provenance_check'
      AND pg_get_constraintdef(oid) LIKE '%products%'
  ),
  'Inventory provenance constraint supports atomic product catalog imports'
);
SELECT ok(
  has_function_privilege('authenticated','public.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)','EXECUTE'),
  'Authenticated users can execute the public import RPC'
);
SELECT ok(
  NOT has_function_privilege('anon','public.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)','EXECUTE'),
  'Anonymous users cannot execute the public import RPC'
);

SELECT * FROM finish();
ROLLBACK;
