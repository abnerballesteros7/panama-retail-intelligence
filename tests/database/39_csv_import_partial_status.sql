BEGIN;
SELECT plan(1);
SELECT ok(
    EXISTS (
        SELECT 1
          FROM pg_constraint
         WHERE conrelid = 'public.csv_imports'::regclass
           AND conname = 'csv_imports_status_check'
           AND pg_get_constraintdef(oid) LIKE '%partial%'
    ),
    'csv_imports accepts the explicit partial outcome'
);
SELECT * FROM finish();
ROLLBACK;
