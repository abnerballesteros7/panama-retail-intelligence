-- PRI: create a catalog item, its current sale price and opening stock atomically.
-- The function is SECURITY INVOKER: all table writes remain subject to the caller's RLS policies.

ALTER TABLE public.products
  ADD COLUMN IF NOT EXISTS cost_price numeric(14,4);

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.products'::regclass
      AND conname = 'products_cost_price_nonnegative'
  ) THEN
    ALTER TABLE public.products
      ADD CONSTRAINT products_cost_price_nonnegative
      CHECK (cost_price IS NULL OR cost_price >= 0);
  END IF;
END
$$;

CREATE OR REPLACE FUNCTION public.pri_create_product_with_opening_stock(
  p_supermarket_id bigint,
  p_sku text,
  p_barcode text,
  p_name text,
  p_brand text,
  p_category text,
  p_unit text,
  p_cost_price numeric,
  p_sale_price numeric,
  p_initial_stock numeric,
  p_minimum_stock numeric
)
RETURNS bigint
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
  v_actor uuid := auth.uid();
  v_product_id bigint;
BEGIN
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'Authentication required' USING ERRCODE = '28000';
  END IF;
  IF p_supermarket_id IS NULL OR NOT private.can_access_supermarket(p_supermarket_id) THEN
    RAISE EXCEPTION 'Branch access denied' USING ERRCODE = '42501';
  END IF;
  IF NOT private.has_permission(p_supermarket_id, 'products.create')
     OR NOT private.has_permission(p_supermarket_id, 'inventory.update')
     OR NOT private.has_permission(p_supermarket_id, 'prices.create') THEN
    RAISE EXCEPTION 'Missing product, inventory or pricing permission' USING ERRCODE = '42501';
  END IF;
  IF p_name IS NULL OR length(btrim(p_name)) NOT BETWEEN 1 AND 180
     OR p_unit IS NULL OR length(btrim(p_unit)) NOT BETWEEN 1 AND 30
     OR p_sale_price IS NULL OR p_sale_price < 0
     OR (p_cost_price IS NOT NULL AND p_cost_price < 0)
     OR p_initial_stock IS NULL OR p_initial_stock < 0
     OR p_minimum_stock IS NULL OR p_minimum_stock < 0 THEN
    RAISE EXCEPTION 'Invalid product or inventory values' USING ERRCODE = '22023';
  END IF;

  IF p_sku IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.products p
    WHERE p.supermarket_id = p_supermarket_id
      AND lower(btrim(p.sku)) = lower(btrim(p_sku))
  ) THEN
    RAISE EXCEPTION 'SKU already exists in this branch' USING ERRCODE = '23505';
  END IF;
  IF p_barcode IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.products p
    WHERE p.supermarket_id = p_supermarket_id
      AND btrim(p.barcode) = btrim(p_barcode)
  ) THEN
    RAISE EXCEPTION 'Barcode already exists in this branch' USING ERRCODE = '23505';
  END IF;

  INSERT INTO public.products (
    supermarket_id, sku, barcode, name, brand, category, unit, cost_price, is_active
  ) VALUES (
    p_supermarket_id, nullif(btrim(p_sku), ''), nullif(btrim(p_barcode), ''),
    btrim(p_name), nullif(btrim(p_brand), ''), nullif(btrim(p_category), ''),
    btrim(p_unit), p_cost_price, true
  )
  RETURNING id INTO v_product_id;

  INSERT INTO public.inventory (
    supermarket_id, product_id, stock_quantity, minimum_stock
  ) VALUES (
    p_supermarket_id, v_product_id, p_initial_stock, p_minimum_stock
  );

  INSERT INTO public.price_history (
    supermarket_id, product_id, price, source
  ) VALUES (
    p_supermarket_id, v_product_id, p_sale_price, 'manual'
  );

  IF p_initial_stock > 0 THEN
    INSERT INTO public.inventory_movements (
      supermarket_id, product_id, movement_type, quantity_delta,
      stock_before, stock_after, reason, reference, created_by
    ) VALUES (
      p_supermarket_id, v_product_id, 'opening_balance', p_initial_stock,
      0, p_initial_stock, 'Saldo inicial al crear el producto',
      'Alta manual de producto', v_actor
    );
  END IF;

  RETURN v_product_id;
END;
$function$;

REVOKE ALL ON FUNCTION public.pri_create_product_with_opening_stock(
  bigint, text, text, text, text, text, text, numeric, numeric, numeric, numeric
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.pri_create_product_with_opening_stock(
  bigint, text, text, text, text, text, text, numeric, numeric, numeric, numeric
) TO authenticated;
