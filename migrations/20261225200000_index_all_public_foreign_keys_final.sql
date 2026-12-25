BEGIN;

-- Run after every schema migration: later feature migrations may introduce
-- foreign keys after the original FK-index pass. Add only missing indexes,
-- preserving all existing valid indexes and constraints.
DO $$
DECLARE
    fk record;
    index_name text;
BEGIN
    FOR fk IN
        SELECT
            c.oid AS constraint_oid,
            c.conrelid AS table_oid,
            c.conname AS constraint_name,
            c.conkey AS key_columns,
            string_agg(format('%I', a.attname), ', ' ORDER BY k.ord) AS columns_sql
        FROM pg_constraint c
        CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord)
        JOIN pg_attribute a
          ON a.attrelid = c.conrelid
         AND a.attnum = k.attnum
         AND NOT a.attisdropped
        WHERE c.contype = 'f'
          AND c.connamespace = 'public'::regnamespace
        GROUP BY c.oid, c.conrelid, c.conname, c.conkey
    LOOP
        IF NOT EXISTS (
            SELECT 1
              FROM pg_index i
             WHERE i.indrelid = fk.table_oid
               AND i.indisvalid
               AND i.indisready
               AND i.indpred IS NULL
               AND (
                   SELECT array_agg(k.attnum ORDER BY k.ord)
                     FROM unnest(i.indkey::smallint[])
                          WITH ORDINALITY AS k(attnum, ord)
                    WHERE k.ord <= cardinality(fk.key_columns)
               ) = fk.key_columns
        ) THEN
            index_name := left(
                (fk.table_oid::regclass::text || '_' ||
                 fk.constraint_name || '_' ||
                 substr(md5(fk.constraint_oid::text), 1, 8) || '_fk_idx'),
                63
            );
            EXECUTE format(
                'CREATE INDEX %I ON %s (%s)',
                index_name,
                fk.table_oid::regclass,
                fk.columns_sql
            );
        END IF;
    END LOOP;
END
$$;

COMMIT;
