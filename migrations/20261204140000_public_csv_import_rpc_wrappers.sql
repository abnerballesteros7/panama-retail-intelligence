BEGIN;

-- PostgREST exposes the public schema, not the private implementation schema.
-- Keep privileged logic private and publish only SECURITY INVOKER RPC adapters.
GRANT USAGE ON SCHEMA private TO authenticated, service_role;

CREATE OR REPLACE FUNCTION public.pri_import_product_with_provenance(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_source_row_number integer,
    p_name text,
    p_sku text DEFAULT NULL,
    p_barcode text DEFAULT NULL,
    p_brand text DEFAULT NULL,
    p_category text DEFAULT NULL,
    p_unit text DEFAULT NULL
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $$
    SELECT private.pri_import_product_with_provenance(
        p_import_id, p_supermarket_id, p_source_row_number,
        p_name, p_sku, p_barcode, p_brand, p_category, p_unit
    );
$$;

CREATE OR REPLACE FUNCTION public.pri_import_inventory_snapshot(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_product_id bigint,
    p_stock_quantity numeric,
    p_minimum_stock numeric,
    p_source_row_number integer
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $$
    SELECT private.pri_import_inventory_snapshot(
        p_import_id, p_supermarket_id, p_product_id,
        p_stock_quantity, p_minimum_stock, p_source_row_number
    );
$$;

CREATE OR REPLACE FUNCTION public.pri_import_price_with_provenance(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_product_id bigint,
    p_price numeric,
    p_source text,
    p_source_row_number integer
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $$
    SELECT private.pri_import_price_with_provenance(
        p_import_id, p_supermarket_id, p_product_id,
        p_price, p_source, p_source_row_number
    );
$$;

CREATE OR REPLACE FUNCTION public.pri_import_sale_with_provenance(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_external_id text,
    p_sold_at timestamptz,
    p_source text,
    p_items jsonb
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $$
    SELECT private.pri_import_sale_with_provenance(
        p_import_id, p_supermarket_id, p_external_id,
        p_sold_at, p_source, p_items
    );
$$;

REVOKE ALL ON FUNCTION public.pri_import_product_with_provenance(
    bigint,bigint,integer,text,text,text,text,text,text
) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_import_inventory_snapshot(
    bigint,bigint,bigint,numeric,numeric,integer
) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_import_price_with_provenance(
    bigint,bigint,bigint,numeric,text,integer
) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.pri_import_sale_with_provenance(
    bigint,bigint,text,timestamptz,text,jsonb
) FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION public.pri_import_product_with_provenance(
    bigint,bigint,integer,text,text,text,text,text,text
) TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_import_inventory_snapshot(
    bigint,bigint,bigint,numeric,numeric,integer
) TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_import_price_with_provenance(
    bigint,bigint,bigint,numeric,text,integer
) TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.pri_import_sale_with_provenance(
    bigint,bigint,text,timestamptz,text,jsonb
) TO authenticated, service_role;

COMMENT ON FUNCTION public.pri_import_product_with_provenance(
    bigint,bigint,integer,text,text,text,text,text,text
) IS 'Authenticated PostgREST invoker adapter for the private atomic product import writer.';
COMMENT ON FUNCTION public.pri_import_inventory_snapshot(
    bigint,bigint,bigint,numeric,numeric,integer
) IS 'Authenticated PostgREST invoker adapter for the private atomic inventory snapshot writer.';
COMMENT ON FUNCTION public.pri_import_price_with_provenance(
    bigint,bigint,bigint,numeric,text,integer
) IS 'Authenticated PostgREST invoker adapter for the private append-only price import writer.';
COMMENT ON FUNCTION public.pri_import_sale_with_provenance(
    bigint,bigint,text,timestamptz,text,jsonb
) IS 'Authenticated PostgREST invoker adapter for the private atomic POS ticket import writer.';

COMMIT;
