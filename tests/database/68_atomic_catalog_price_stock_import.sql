BEGIN;

SELECT plan(6);

SELECT ok(
  pg_get_function_arguments('public.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%p_price numeric DEFAULT NULL%'
  AND pg_get_function_arguments('public.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%p_stock_quantity numeric DEFAULT NULL%'
  AND pg_get_function_arguments('public.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%p_minimum_stock numeric DEFAULT NULL%',
  'Catalog import accepts optional sale price, opening stock and minimum stock'
);

SELECT ok(
  pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%prices.create%'
  AND pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%inventory.update%',
  'Optional price and stock writes enforce their own branch permissions'
);

SELECT ok(
  pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%price_history%'
  AND pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%catalog_import%',
  'Sale price is recorded in price history with catalog provenance'
);

SELECT ok(
  pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%inventory_movements%'
  AND pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%csv-inventory:%',
  'Opening stock is recorded in the inventory movement ledger with an idempotency key'
);

SELECT ok(
  pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%row_fingerprint%'
  AND pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%v_existing.status = ''committed''%',
  'Catalog row replay is protected by the import row fingerprint'
);

SELECT ok(
  pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%v_import.uploaded_by IS DISTINCT FROM v_actor%'
  AND pg_get_functiondef('private.pri_import_product_catalog_row(bigint,bigint,integer,text,text,text,text,text,text,numeric,numeric,numeric)'::regprocedure) LIKE '%private.can_access_supermarket%',
  'Catalog import verifies uploader identity and branch access'
);

SELECT * FROM finish();
ROLLBACK;
