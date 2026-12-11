BEGIN;

SELECT plan(24);

SELECT ok(to_regclass('public.organization_modules') IS NOT NULL,
    'Existe el catálogo de módulos por organización');
SELECT ok(to_regclass('public.organization_module_audit') IS NOT NULL,
    'Existe el historial de cambios de módulos');
SELECT is(
    (SELECT count(*)::int FROM pg_tables
     WHERE schemaname='public' AND tablename LIKE 'foodtrace_%'),
    14,
    'FoodTrace crea sus 14 tablas operativas y de trazabilidad'
);
SELECT is(
    (SELECT count(*)::int
     FROM pg_class c
     JOIN pg_namespace n ON n.oid=c.relnamespace
     WHERE n.nspname='public'
       AND c.relkind IN ('r','p')
       AND c.relname LIKE 'foodtrace_%'
       AND c.relrowsecurity),
    14,
    'Las 14 tablas FoodTrace tienen RLS habilitado'
);
SELECT ok(
    (SELECT relrowsecurity FROM pg_class WHERE oid='public.organization_modules'::regclass)
    AND
    (SELECT relrowsecurity FROM pg_class WHERE oid='public.organization_module_audit'::regclass),
    'Las tablas de entitlements y su auditoría tienen RLS'
);
SELECT ok(to_regprocedure('private.organization_has_module(bigint,text)') IS NOT NULL,
    'Existe el verificador de entitlements');
SELECT ok(to_regprocedure('private.foodtrace_can_access(bigint,bigint,boolean)') IS NOT NULL,
    'Existe el límite común de autorización FoodTrace');
SELECT is(
    (SELECT count(*)::int FROM pg_proc p
     JOIN pg_namespace n ON n.oid=p.pronamespace
     WHERE n.nspname='public' AND p.proname LIKE 'foodtrace_%'
       AND NOT p.prosecdef),
    4,
    'Las cuatro RPC públicas FoodTrace son SECURITY INVOKER'
);
SELECT is(
    (SELECT count(*)::int FROM pg_proc p
     JOIN pg_namespace n ON n.oid=p.pronamespace
     WHERE n.nspname='public' AND p.proname LIKE 'foodtrace_%'
       AND p.prosecdef),
    0,
    'No hay RPC SECURITY DEFINER expuestas en public'
);
SELECT ok(
    NOT has_function_privilege('anon','private.foodtrace_can_access(bigint,bigint,boolean)','EXECUTE'),
    'anon no puede ejecutar el helper privado FoodTrace'
);
SELECT ok(
    has_function_privilege('authenticated','private.foodtrace_can_access(bigint,bigint,boolean)','EXECUTE'),
    'authenticated puede usar el helper privado sujeto a su validación interna'
);
SELECT ok(
    has_function_privilege('authenticated','public.foodtrace_post_receipt(bigint,bigint,bigint,text,numeric,bigint,text,date,text,text)','EXECUTE'),
    'authenticated puede invocar la RPC de recepción'
);
SELECT ok(
    NOT has_function_privilege('anon','public.foodtrace_post_receipt(bigint,bigint,bigint,text,numeric,bigint,text,date,text,text)','EXECUTE'),
    'anon no puede invocar la RPC de recepción'
);
SELECT ok(
    NOT has_table_privilege('authenticated','public.foodtrace_lot_movements','INSERT')
    AND NOT has_table_privilege('authenticated','public.foodtrace_lot_movements','UPDATE')
    AND NOT has_table_privilege('authenticated','public.foodtrace_lot_movements','DELETE'),
    'El ledger de movimientos no admite escrituras directas'
);
SELECT ok(
    NOT has_table_privilege('authenticated','public.foodtrace_production_inputs','INSERT')
    AND NOT has_table_privilege('authenticated','public.foodtrace_production_inputs','UPDATE')
    AND NOT has_table_privilege('authenticated','public.foodtrace_production_inputs','DELETE'),
    'Los consumos de producción no admiten escrituras directas'
);
SELECT ok(
    NOT has_table_privilege('authenticated','public.foodtrace_quality_events','INSERT')
    AND NOT has_table_privilege('authenticated','public.foodtrace_quality_events','UPDATE')
    AND NOT has_table_privilege('authenticated','public.foodtrace_quality_events','DELETE'),
    'Los eventos de calidad no admiten escrituras directas'
);
SELECT ok(
    NOT has_table_privilege('authenticated','public.foodtrace_shelf_life_rule_events','INSERT')
    AND NOT has_table_privilege('authenticated','public.foodtrace_shelf_life_rule_events','UPDATE')
    AND NOT has_table_privilege('authenticated','public.foodtrace_shelf_life_rule_events','DELETE'),
    'El historial de vida útil es de solo lectura para usuarios de aplicación'
);
SELECT ok(
    NOT has_table_privilege('authenticated','public.foodtrace_lots','INSERT')
    AND NOT has_table_privilege('authenticated','public.foodtrace_lots','UPDATE')
    AND NOT has_table_privilege('authenticated','public.foodtrace_lots','DELETE'),
    'Los lotes solo cambian mediante operaciones transaccionales'
);
SELECT ok(
    NOT has_table_privilege('authenticated','public.foodtrace_dispatches','INSERT')
    AND NOT has_table_privilege('authenticated','public.foodtrace_dispatches','UPDATE')
    AND NOT has_table_privilege('authenticated','public.foodtrace_dispatches','DELETE'),
    'Los despachos solo cambian mediante operaciones transaccionales'
);
SELECT ok(
    has_table_privilege('authenticated','public.foodtrace_storage_observations','INSERT')
    AND NOT has_table_privilege('authenticated','public.foodtrace_storage_observations','UPDATE')
    AND NOT has_table_privilege('authenticated','public.foodtrace_storage_observations','DELETE'),
    'Las observaciones se pueden registrar pero no alterar ni borrar'
);
SELECT ok(
    EXISTS (SELECT 1 FROM pg_trigger
            WHERE tgname='initialize_organization_modules' AND NOT tgisinternal),
    'Las organizaciones nuevas reciben entitlements iniciales'
);
SELECT ok(
    EXISTS (SELECT 1 FROM pg_trigger
            WHERE tgname='foodtrace_audit_shelf_life_rule' AND NOT tgisinternal),
    'Los cambios de vigencia generan historial de vida útil'
);
SELECT ok(
    EXISTS (SELECT 1 FROM pg_indexes
            WHERE schemaname='public'
              AND indexname='foodtrace_shelf_life_one_active_open_rule_idx'),
    'Existe el índice de protección para reglas abiertas'
);
SELECT ok(
    EXISTS (SELECT 1 FROM pg_policies
            WHERE schemaname='public'
              AND tablename='organization_modules'
              AND policyname='organization_modules_manage_super_admin'),
    'Solo Super Admin administra los entitlements de módulos'
);

SELECT * FROM finish();
ROLLBACK;
