# Revisión de seguridad — RPC de importación diaria

**Fecha:** 2026-12-02  
**Proyecto:** Panama Retail Intelligence  
**Estado:** refactorización de la frontera API implementada en rama; pendiente CI y validación del linter alojado.

## Diseño y hallazgos

La importación diaria necesita privilegios elevados para insertar en una sola transacción el hecho diario y su snapshot inmutable, mientras conserva RLS en las tablas. El uso de `SECURITY DEFINER` es deliberado para la implementación interna, pero no es necesario exponer esa función privilegiada en el esquema API público.

La migración `private_daily_sales_import_rpc`:
1. Mueve la implementación existente a `private.pri_import_daily_sales_observation`.
2. Crea una función pública con la misma firma como `SECURITY INVOKER`.
3. El wrapper público delega en la implementación privada.
4. El esquema `private` no se expone por PostgREST.
5. La implementación privada conserva `search_path` vacío, propietario controlado y validaciones explícitas de actor, tenant, permisos, estado, cobertura, producto y límites.
6. Se revoca EXECUTE a PUBLIC y anon; authenticated puede ejecutar el wrapper y la implementación interna para permitir la delegación.

El cliente Streamlit continúa llamando `supabase.rpc("pri_import_daily_sales_observation", ...)`; el contrato y los parámetros no cambian.

## Controles

- El endpoint público es SECURITY INVOKER.
- La implementación privada es SECURITY DEFINER, tiene `search_path` vacío y propietario `postgres`.
- PUBLIC y anon no reciben EXECUTE.
- Employee con acceso de lectura no puede importar sin `imports.create` y `sales.create`.
- Se mantienen los controles de actor, sucursal, importación, cobertura, producto, duplicados, inmutabilidad y aislamiento entre tenants.
- La tabla de snapshots no permite escrituras directas a authenticated.

Las pruebas pgTAP usan fixtures aislados y `ROLLBACK`; no insertan datos en Supabase alojado.

## Hallazgo independiente: defaults del rol proveedor

Los defaults del rol `supabase_admin` en `public` todavía incluyen grants a anon/authenticated. La sesión de migración disponible ejecuta como `postgres`, no es miembro de `supabase_admin` y no puede cambiar esos default ACL. No se encontraron funciones actuales de aplicación propiedad de `supabase_admin` con EXECUTE efectivo para anon/authenticated.

La mitigación operativa es crear objetos de aplicación bajo `postgres` y verificar propietario y ACL en cada migración. Resolver los defaults del rol proveedor requiere un mecanismo soportado por Supabase.

## Límites

El refactor debe confirmarse con el linter de Supabase después de aplicar la migración y con una prueba alojada de la llamada RPC autenticada. No sustituye la auditoría CRUD completa de todas las tablas ni la validación E2E con cuentas y datos representativos.

La Etapa 7 continúa abierta. No habilita pronósticos comerciales ni certifica precisión.
