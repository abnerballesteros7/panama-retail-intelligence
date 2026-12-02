BEGIN;

SELECT plan(1);

SELECT ok(
    NOT EXISTS (
        SELECT 1
          FROM pg_constraint c
         WHERE c.contype = 'f'
           AND c.connamespace = 'public'::regnamespace
           AND NOT EXISTS (
               SELECT 1
                 FROM pg_index i
                WHERE i.indrelid = c.conrelid
                  AND i.indisvalid
                  AND i.indisready
                  AND i.indpred IS NULL
                  AND (
                      SELECT array_agg(k.attnum ORDER BY k.ord)
                        FROM unnest(i.indkey::smallint[])
                             WITH ORDINALITY AS k(attnum, ord)
                       WHERE k.ord <= cardinality(c.conkey)
                  ) = c.conkey
           )
    ),
    'Every public foreign key has a valid non-partial index with matching leading columns'
);

SELECT * FROM finish();
ROLLBACK;
