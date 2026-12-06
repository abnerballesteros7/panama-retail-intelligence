BEGIN;

-- Use the same ASCII case-folding and whitespace definition as the Python
-- importer. POSIX [[:space:]] covers the ASCII whitespace characters accepted
-- by the application; non-ASCII barcode characters are preserved verbatim.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM public.products
        WHERE nullif(
            regexp_replace(
                translate(barcode, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),
                '[[:space:]]+', '', 'g'
            ),
            ''
        ) IS NOT NULL
        GROUP BY supermarket_id,
                 regexp_replace(
                     translate(barcode, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),
                     '[[:space:]]+', '', 'g'
                 )
        HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION
            'Cannot enforce branch barcode uniqueness: duplicate normalized barcodes already exist';
    END IF;
END;
$$;

CREATE UNIQUE INDEX IF NOT EXISTS products_branch_barcode_normalized_uidx
ON public.products (
    supermarket_id,
    (
        regexp_replace(
            translate(barcode, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),
            '[[:space:]]+', '', 'g'
        )
    )
)
WHERE nullif(
    regexp_replace(
        translate(barcode, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),
        '[[:space:]]+', '', 'g'
    ),
    ''
) IS NOT NULL;

CREATE OR REPLACE FUNCTION private.pri_import_product_with_provenance(
 p_import_id bigint, p_supermarket_id bigint, p_source_row_number integer,
 p_name text, p_sku text DEFAULT NULL, p_barcode text DEFAULT NULL,
 p_brand text DEFAULT NULL, p_category text DEFAULT NULL, p_unit text DEFAULT NULL
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO '' AS $$
DECLARE
 v_actor uuid := (SELECT auth.uid()); v_import public.csv_imports%ROWTYPE;
 v_product_id bigint; v_sku text := nullif(btrim(p_sku), '');
 v_barcode text := nullif(btrim(p_barcode), '');
 v_barcode_key text;
BEGIN
 IF v_actor IS NULL OR p_import_id IS NULL OR p_supermarket_id IS NULL
 OR p_source_row_number IS NULL OR p_source_row_number < 2 OR p_source_row_number > 10001
 OR p_name IS NULL OR length(btrim(p_name)) = 0 OR length(btrim(p_name)) > 240
 OR (v_sku IS NOT NULL AND length(v_sku) > 160)
 OR (v_barcode IS NOT NULL AND length(btrim(v_barcode)) > 160)
 OR (p_brand IS NOT NULL AND length(btrim(p_brand)) > 160)
 OR (p_category IS NOT NULL AND length(btrim(p_category)) > 160)
 OR (p_unit IS NOT NULL AND length(btrim(p_unit)) > 160) THEN
  RAISE EXCEPTION 'Invalid product import row' USING ERRCODE = '22023';
 END IF;
 IF NOT private.can_access_supermarket(p_supermarket_id)
 OR NOT private.has_permission(p_supermarket_id, 'imports.create')
 OR NOT private.has_permission(p_supermarket_id, 'products.create') THEN
  RAISE EXCEPTION 'Not authorized to import products for this branch' USING ERRCODE = '42501';
 END IF;
 SELECT * INTO v_import FROM public.csv_imports i
 WHERE i.id = p_import_id AND i.supermarket_id = p_supermarket_id FOR UPDATE;
 IF NOT FOUND OR v_import.import_type <> 'products' OR v_import.status <> 'processing'
 OR v_import.uploaded_by IS DISTINCT FROM v_actor THEN
  RAISE EXCEPTION 'Import record, actor, status or branch mismatch' USING ERRCODE = '42501';
 END IF;
 IF v_sku IS NOT NULL THEN
  -- Preserve the original SKU advisory-lock key for compatibility with other
  -- callers that may already serialize on this exact key.
  PERFORM pg_catalog.pg_advisory_xact_lock(
   pg_catalog.hashtextextended(p_supermarket_id::text || ':' || lower(v_sku), 0)
  );
  IF EXISTS (
   SELECT 1 FROM public.products p
   WHERE p.supermarket_id = p_supermarket_id
     AND lower(btrim(p.sku)) = lower(v_sku)
  ) THEN
   RAISE EXCEPTION 'Product SKU already exists in this branch' USING ERRCODE = '23505';
  END IF;
 END IF;
 IF v_barcode IS NOT NULL THEN
  v_barcode_key := regexp_replace(
   translate(v_barcode, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),
   '[[:space:]]+', '', 'g'
  );
  IF v_barcode_key <> '' THEN
   PERFORM pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended(p_supermarket_id::text || ':barcode:' || v_barcode_key, 0)
   );
   IF EXISTS (
    SELECT 1 FROM public.products p
    WHERE p.supermarket_id = p_supermarket_id
      AND nullif(
       regexp_replace(
        translate(p.barcode, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),
        '[[:space:]]+', '', 'g'
       ),
       ''
      ) = v_barcode_key
   ) THEN
    RAISE EXCEPTION 'Product barcode already exists in this branch' USING ERRCODE = '23505';
   END IF;
  END IF;
 END IF;
 INSERT INTO public.products (supermarket_id,name,sku,barcode,brand,category,unit,is_active)
 VALUES (p_supermarket_id,btrim(p_name),v_sku,v_barcode,nullif(btrim(p_brand),''),nullif(btrim(p_category),''),nullif(btrim(p_unit),''),true)
 RETURNING id INTO v_product_id;
 INSERT INTO public.csv_import_rows (import_id,supermarket_id,source_row_number,status,target_table,target_record_id,created_by)
 VALUES (p_import_id,p_supermarket_id,p_source_row_number,'committed','products',v_product_id,v_actor);
 RETURN jsonb_build_object('accepted',true,'import_id',p_import_id,'source_row_number',p_source_row_number,'target_record_id',v_product_id);
END; $$;

REVOKE ALL ON FUNCTION private.pri_import_product_with_provenance(bigint,bigint,integer,text,text,text,text,text,text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.pri_import_product_with_provenance(bigint,bigint,integer,text,text,text,text,text,text) TO authenticated;

COMMIT;
