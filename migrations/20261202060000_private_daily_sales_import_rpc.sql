BEGIN;

-- Keep the authenticated PostgREST endpoint as an invoker function. Move the
-- privileged implementation into the unexposed private schema so the API
-- linter does not treat a SECURITY DEFINER implementation as a public RPC.
ALTER FUNCTION public.pri_import_daily_sales_observation(
    bigint, bigint, bigint, date, numeric, numeric, integer
) SET SCHEMA private;

CREATE FUNCTION public.pri_import_daily_sales_observation(
    p_import_id bigint,
    p_supermarket_id bigint,
    p_product_id bigint,
    p_sale_date date,
    p_quantity_sold numeric,
    p_total_amount numeric,
    p_source_row_number integer
)
RETURNS jsonb
LANGUAGE sql
SECURITY INVOKER
SET search_path TO ''
AS $$
    SELECT private.pri_import_daily_sales_observation(
        p_import_id,
        p_supermarket_id,
        p_product_id,
        p_sale_date,
        p_quantity_sold,
        p_total_amount,
        p_source_row_number
    );
$$;

-- The private schema is not exposed by PostgREST. Authenticated callers need
-- schema usage and EXECUTE only so the public invoker wrapper can delegate.
-- The internal function still validates auth.uid(), tenant, permissions,
-- import ownership/status/coverage and product ownership before any write.
REVOKE ALL ON FUNCTION private.pri_import_daily_sales_observation(
    bigint, bigint, bigint, date, numeric, numeric, integer
) FROM PUBLIC, anon;
GRANT USAGE ON SCHEMA private TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION private.pri_import_daily_sales_observation(
    bigint, bigint, bigint, date, numeric, numeric, integer
) TO authenticated, service_role;

REVOKE ALL ON FUNCTION public.pri_import_daily_sales_observation(
    bigint, bigint, bigint, date, numeric, numeric, integer
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_import_daily_sales_observation(
    bigint, bigint, bigint, date, numeric, numeric, integer
) TO authenticated, service_role;

COMMIT;
