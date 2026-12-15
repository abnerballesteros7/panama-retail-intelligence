BEGIN;

-- Provision one random 256-bit key in Supabase Vault. The plaintext is never
-- returned by this migration or exposed through the Data API.
DO $provision$
BEGIN
    IF to_regclass('vault.secrets') IS NULL
       OR to_regclass('vault.decrypted_secrets') IS NULL THEN
        RAISE EXCEPTION 'Supabase Vault is required for import row fingerprints';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM vault.secrets WHERE name = 'pri_import_row_hmac_v1'
    ) THEN
        PERFORM vault.create_secret(
            encode(extensions.gen_random_bytes(32), 'hex'),
            'pri_import_row_hmac_v1',
            'PRI CSV import row HMAC-SHA256 key version 1'
        );
    END IF;
END;
$provision$;

ALTER TABLE public.csv_import_rows
    ADD COLUMN IF NOT EXISTS fingerprint_occurrence integer NOT NULL DEFAULT 1;

ALTER TABLE public.csv_import_rows
    ADD CONSTRAINT csv_import_rows_fingerprint_occurrence_check
    CHECK (fingerprint_occurrence > 0);

CREATE OR REPLACE FUNCTION private.pri_import_row_hmac(
    p_supermarket_id bigint,
    p_import_type text,
    p_payload jsonb
)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_key text;
    v_message text;
BEGIN
    IF p_supermarket_id IS NULL OR p_import_type IS NULL
       OR p_payload IS NULL OR jsonb_typeof(p_payload) <> 'object' THEN
        RAISE EXCEPTION 'Invalid import fingerprint payload' USING ERRCODE = '22023';
    END IF;

    SELECT ds.decrypted_secret
      INTO v_key
      FROM vault.decrypted_secrets ds
     WHERE ds.name = 'pri_import_row_hmac_v1';

    IF v_key IS NULL OR v_key !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'Import fingerprint key is unavailable' USING ERRCODE = '55000';
    END IF;

    v_message := jsonb_build_object(
        'version', 1,
        'supermarket_id', p_supermarket_id,
        'import_type', p_import_type,
        'payload', p_payload
    )::text;

    RETURN encode(
        extensions.hmac(
            convert_to(v_message, 'UTF8'),
            decode(v_key, 'hex'),
            'sha256'
        ),
        'hex'
    );
END;
$function$;

CREATE OR REPLACE FUNCTION private.pri_set_import_row_fingerprint()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_import_type text;
    v_payload jsonb;
    v_fingerprint text;
    v_existing_occurrence integer;
    v_next_occurrence integer;
BEGIN
    IF NEW.status <> 'committed' THEN
        RETURN NEW;
    END IF;

    IF NEW.target_table IS NULL OR NEW.target_record_id IS NULL
       OR NEW.target_record_id <= 0 THEN
        RAISE EXCEPTION 'Committed import provenance requires a positive destination ID'
            USING ERRCODE = '23514';
    END IF;

    SELECT i.import_type
      INTO v_import_type
      FROM public.csv_imports i
     WHERE i.id = NEW.import_id
       AND i.supermarket_id = NEW.supermarket_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Import fingerprint parent not found'
            USING ERRCODE = '23503';
    END IF;

    CASE
        WHEN v_import_type = 'products' AND NEW.target_table = 'products' THEN
            SELECT jsonb_build_object(
                'name', p.name,
                'sku', p.sku,
                'barcode', p.barcode,
                'brand', p.brand,
                'category', p.category,
                'unit', p.unit
            )
              INTO v_payload
              FROM public.products p
             WHERE p.id = NEW.target_record_id
               AND p.supermarket_id = NEW.supermarket_id;

        WHEN v_import_type = 'daily_sales' AND NEW.target_table = 'daily_sales' THEN
            SELECT jsonb_build_object(
                'product_id', d.product_id,
                'sale_date', d.sale_date,
                'quantity_sold', d.quantity_sold,
                'total_amount', d.total_amount
            )
              INTO v_payload
              FROM public.daily_sales d
             WHERE d.id = NEW.target_record_id
               AND d.supermarket_id = NEW.supermarket_id;

        WHEN v_import_type = 'inventory' AND NEW.target_table = 'inventory' THEN
            SELECT jsonb_build_object(
                'product_id', i.product_id,
                'stock_quantity', i.stock_quantity,
                'minimum_stock', i.minimum_stock
            )
              INTO v_payload
              FROM public.inventory i
             WHERE i.id = NEW.target_record_id
               AND i.supermarket_id = NEW.supermarket_id;

        WHEN v_import_type = 'prices' AND NEW.target_table = 'price_history' THEN
            SELECT jsonb_build_object(
                'product_id', p.product_id,
                'price', p.price,
                'source', p.source
            )
              INTO v_payload
              FROM public.price_history p
             WHERE p.id = NEW.target_record_id
               AND p.supermarket_id = NEW.supermarket_id;

        WHEN v_import_type = 'individual_sales' AND NEW.target_table = 'sales' THEN
            SELECT jsonb_build_object(
                'external_id', s.external_id,
                'sold_at_utc', to_char(
                    s.sold_at AT TIME ZONE 'UTC',
                    'YYYY-MM-DD"T"HH24:MI:SS.US'
                ),
                'total_amount', s.total_amount,
                'items', COALESCE((
                    SELECT jsonb_agg(
                        jsonb_build_object(
                            'product_id', si.product_id,
                            'quantity', si.quantity,
                            'unit_price', si.unit_price,
                            'discount', si.discount
                        )
                        ORDER BY si.product_id, si.quantity, si.unit_price, si.discount
                    )
                    FROM public.sale_items si
                    WHERE si.sale_id = s.id
                      AND si.supermarket_id = s.supermarket_id
                ), '[]'::jsonb)
            )
              INTO v_payload
              FROM public.sales s
             WHERE s.id = NEW.target_record_id
               AND s.supermarket_id = NEW.supermarket_id;

        ELSE
            RAISE EXCEPTION 'Import type and destination table do not match'
                USING ERRCODE = '23514';
    END CASE;

    IF v_payload IS NULL THEN
        RAISE EXCEPTION 'Import fingerprint destination record not found'
            USING ERRCODE = '23503';
    END IF;

    v_fingerprint := private.pri_import_row_hmac(
        NEW.supermarket_id,
        v_import_type,
        v_payload
    );

    IF NEW.row_fingerprint IS NOT NULL
       AND (
           NEW.row_fingerprint IS DISTINCT FROM v_fingerprint
           OR NEW.fingerprint_key_version IS DISTINCT FROM 1
       ) THEN
        RAISE EXCEPTION 'Staged import fingerprint does not match committed data'
            USING ERRCODE = '55000';
    END IF;

    NEW.row_fingerprint := v_fingerprint;
    NEW.fingerprint_key_version := 1;

    IF NEW.target_table = 'sales' THEN
        SELECT r.fingerprint_occurrence
          INTO v_existing_occurrence
          FROM public.csv_import_rows r
         WHERE r.import_id = NEW.import_id
           AND r.row_fingerprint = v_fingerprint
           AND r.target_table = 'sales'
           AND r.target_record_id = NEW.target_record_id
         ORDER BY r.source_row_number
         LIMIT 1;

        IF v_existing_occurrence IS NOT NULL THEN
            NEW.fingerprint_occurrence := v_existing_occurrence;
        ELSE
            SELECT COALESCE(MAX(r.fingerprint_occurrence), 0) + 1
              INTO v_next_occurrence
              FROM public.csv_import_rows r
             WHERE r.import_id = NEW.import_id
               AND r.row_fingerprint = v_fingerprint;
            NEW.fingerprint_occurrence := v_next_occurrence;
        END IF;
    ELSE
        SELECT COALESCE(MAX(r.fingerprint_occurrence), 0) + 1
          INTO v_next_occurrence
          FROM public.csv_import_rows r
         WHERE r.import_id = NEW.import_id
           AND r.row_fingerprint = v_fingerprint;
        NEW.fingerprint_occurrence := v_next_occurrence;
    END IF;

    RETURN NEW;
END;
$function$;

DROP TRIGGER IF EXISTS csv_import_rows_set_fingerprint
    ON public.csv_import_rows;

CREATE TRIGGER csv_import_rows_set_fingerprint
BEFORE INSERT ON public.csv_import_rows
FOR EACH ROW
EXECUTE FUNCTION private.pri_set_import_row_fingerprint();

REVOKE ALL ON FUNCTION private.pri_import_row_hmac(bigint,text,jsonb)
    FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION private.pri_set_import_row_fingerprint()
    FROM PUBLIC, anon, authenticated;

COMMENT ON COLUMN public.csv_import_rows.row_fingerprint IS
    'Server-generated HMAC-SHA256 over canonical destination data, branch and import type; raw values and key material are never stored.';
COMMENT ON COLUMN public.csv_import_rows.fingerprint_key_version IS
    'Version of the Vault-managed HMAC key used for row_fingerprint.';
COMMENT ON COLUMN public.csv_import_rows.fingerprint_occurrence IS
    'One-based occurrence for identical row fingerprints within an import; POS lines in the same ticket share one occurrence.';

COMMIT;
