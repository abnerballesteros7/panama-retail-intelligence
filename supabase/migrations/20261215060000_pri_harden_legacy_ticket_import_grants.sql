BEGIN;

-- This legacy ticket writer is retained for compatibility, but it must never
-- be callable by anonymous sessions. The supported CSV import path is the
-- provenance-aware RPC; the POS path is pri_post_sale_with_inventory.
REVOKE ALL ON FUNCTION public.pri_import_sale_with_items(
    bigint, text, timestamptz, text, jsonb
) FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION public.pri_import_sale_with_items(
    bigint, text, timestamptz, text, jsonb
) TO authenticated;

COMMENT ON FUNCTION public.pri_import_sale_with_items(
    bigint, text, timestamptz, text, jsonb
) IS 'Legacy authenticated-only ticket import adapter. Prefer pri_import_sale_with_provenance for CSV imports and pri_post_sale_with_inventory for live POS posting.';

COMMIT;
