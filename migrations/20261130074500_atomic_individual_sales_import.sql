-- PRI Stage 5: atomic import of individual POS tickets.
-- Each RPC call inserts one sale and every line in the same transaction.

CREATE UNIQUE INDEX IF NOT EXISTS uq_sales_branch_external_id
    ON public.sales (supermarket_id, external_id)
    WHERE external_id IS NOT NULL;

CREATE OR REPLACE FUNCTION public.pri_import_sale_with_items(
    p_supermarket_id bigint,
    p_external_id text,
    p_sold_at timestamptz,
    p_source text,
    p_items jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
SET search_path = ''
AS $$
DECLARE
    v_sale_id bigint;
    v_total numeric(14,4);
    v_item_count integer;
BEGIN
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'Authentication required' USING ERRCODE = '42501';
    END IF;
    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'sales.create') THEN
        RAISE EXCEPTION 'Not authorized to import sales for this branch' USING ERRCODE = '42501';
    END IF;
    IF p_external_id IS NULL OR length(btrim(p_external_id)) = 0 OR length(p_external_id) > 160 THEN
        RAISE EXCEPTION 'Invalid external ticket identifier' USING ERRCODE = '22023';
    END IF;
    IF p_sold_at IS NULL OR p_items IS NULL OR jsonb_typeof(p_items) <> 'array'
       OR jsonb_array_length(p_items) = 0 THEN
        RAISE EXCEPTION 'A ticket requires a timestamp and at least one item' USING ERRCODE = '22023';
    END IF;

    SELECT count(*) INTO v_item_count
    FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);
    IF v_item_count <> jsonb_array_length(p_items) OR EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        WHERE x.product_id IS NULL OR x.quantity IS NULL OR x.quantity <= 0
           OR x.unit_price IS NULL OR x.unit_price < 0
           OR coalesce(x.discount, 0) < 0
           OR coalesce(x.discount, 0) > x.quantity * x.unit_price
    ) THEN
        RAISE EXCEPTION 'Invalid ticket item values' USING ERRCODE = '22023';
    END IF;
    IF EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        LEFT JOIN public.products p
          ON p.id = x.product_id AND p.supermarket_id = p_supermarket_id
        WHERE p.id IS NULL
    ) THEN
        RAISE EXCEPTION 'One or more products do not belong to this branch' USING ERRCODE = '23503';
    END IF;

    SELECT sum(x.quantity * x.unit_price - coalesce(x.discount, 0))
      INTO v_total
    FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    INSERT INTO public.sales (supermarket_id, external_id, sold_at, total_amount, source)
    VALUES (p_supermarket_id, btrim(p_external_id), p_sold_at, v_total, coalesce(nullif(btrim(p_source), ''), 'csv'))
    ON CONFLICT (supermarket_id, external_id) WHERE external_id IS NOT NULL DO NOTHING
    RETURNING id INTO v_sale_id;

    IF v_sale_id IS NULL THEN
        SELECT s.id INTO v_sale_id
        FROM public.sales s
        WHERE s.supermarket_id = p_supermarket_id AND s.external_id = btrim(p_external_id);
        RETURN jsonb_build_object('sale_id', v_sale_id, 'duplicate', true, 'items_inserted', 0);
    END IF;

    INSERT INTO public.sale_items (sale_id, product_id, quantity, unit_price, discount, supermarket_id)
    SELECT v_sale_id, x.product_id, x.quantity, x.unit_price, coalesce(x.discount, 0), p_supermarket_id
    FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    RETURN jsonb_build_object('sale_id', v_sale_id, 'duplicate', false, 'items_inserted', v_item_count, 'total_amount', v_total);
END;
$$;

REVOKE ALL ON FUNCTION public.pri_import_sale_with_items(bigint, text, timestamptz, text, jsonb) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_import_sale_with_items(bigint, text, timestamptz, text, jsonb) TO authenticated;

COMMENT ON FUNCTION public.pri_import_sale_with_items(bigint, text, timestamptz, text, jsonb) IS
    'Atomically imports one POS ticket and its lines; enforces branch access, sales.create, product tenant ownership, and external ticket idempotency.';
