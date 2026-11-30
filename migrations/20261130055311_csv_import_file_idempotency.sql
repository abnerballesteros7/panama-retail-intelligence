-- PRI Stage 5: prevent reprocessing identical files per branch and import type.
-- Existing rows remain valid with a NULL fingerprint.
ALTER TABLE public.csv_imports
    ADD COLUMN IF NOT EXISTS file_hash text;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'csv_imports_file_hash_sha256_check'
          AND conrelid = 'public.csv_imports'::regclass
    ) THEN
        ALTER TABLE public.csv_imports
            ADD CONSTRAINT csv_imports_file_hash_sha256_check
            CHECK (file_hash IS NULL OR file_hash ~ '^[0-9a-f]{64}$')
            NOT VALID;
    END IF;
END
$$;

ALTER TABLE public.csv_imports
    VALIDATE CONSTRAINT csv_imports_file_hash_sha256_check;

CREATE UNIQUE INDEX IF NOT EXISTS uq_csv_imports_branch_type_file_hash
    ON public.csv_imports (supermarket_id, import_type, file_hash)
    WHERE file_hash IS NOT NULL;

COMMENT ON COLUMN public.csv_imports.file_hash IS
    'SHA-256 fingerprint of the exact uploaded file bytes; unique per branch and import type.';
