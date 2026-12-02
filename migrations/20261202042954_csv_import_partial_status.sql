BEGIN;

-- A completed import means every accepted row was persisted without errors.
-- Mixed accepted/rejected rows must be represented explicitly as partial.
ALTER TABLE public.csv_imports
    DROP CONSTRAINT csv_imports_status_check;

ALTER TABLE public.csv_imports
    ADD CONSTRAINT csv_imports_status_check
    CHECK (status = ANY (ARRAY[
        'pending'::text,
        'processing'::text,
        'completed'::text,
        'partial'::text,
        'failed'::text
    ])) NOT VALID;

ALTER TABLE public.csv_imports
    VALIDATE CONSTRAINT csv_imports_status_check;

COMMENT ON COLUMN public.csv_imports.status IS
    'pending, processing, completed (all rows accepted), partial (some rows accepted and some rejected), or failed (no rows accepted).';

COMMIT;
