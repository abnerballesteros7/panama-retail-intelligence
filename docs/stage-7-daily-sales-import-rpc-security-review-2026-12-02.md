# Revisión de seguridad — RPC de importación diaria

**Fecha:** 2026-12-02  
**Proyecto:** Panama Retail Intelligence  
**Estado:** refactorización de la frontera API implementada en rama; pendiente CI y validación del linter alojado.

## Diseño

La importación diaria necesita privilegios elevados para insertar en una transacción el hecho diario y su snapshot inmutable, mientras conserva RLS en las tablas. La migración `private_daily_sales_import_rpc` mueve la implementación `SECURITY DEFINER` a `private.pri_import_daily_sales_observation` y conserva el endpoint público como wrapper `SECURITY INVOKER`.

El wrapper conserva nombre y firma. El cliente Streamlit continúa llamando `supabase.rpc("pri_import_daily_sales_observation", ...)`; no requiere cambios de contrato.

La implementación privada mantiene `search_path` vacío, propietario `postgres`, validación de `auth.uid()`, permisos `imports.create` y `sales.create`, tenant, estado y propietario de importación, período declarado, producto de la sucursal y límites de filas y valores. PUBLIC y anon no reciben EXECUTE. El esquema `private` no debe estar incluido en los esquemas expuestos por PostgREST.

## Pruebas

pgTAP verifica que el wrapper público es SECURITY INVOKER y que la implementación privada es SECURITY DEFINER, con propietario y search_path controlados. También conserva pruebas de autorización por rol, actor, período, estado, producto, duplicados, inmutabilidad y aislamiento cross-tenant. Los fixtures usan ROLLBACK y no escriben datos de prueba en Supabase alojado.

## Hallazgo independiente: defaults del rol proveedor

Los defaults del rol `supabase_admin` en `public` todavía incluyen grants a anon/authenticated. La sesión de migración disponible ejecuta como `postgres`, no es miembro de `supabase_admin` y no puede cambiar esos default ACL. No se encontraron funciones actuales de aplicación propiedad de `supabase_admin` con EXECUTE efectivo para anon/authenticated. La mitigación es crear objetos de aplicación bajo `postgres` y verificar propietario y ACL en cada migración. Resolver los defaults del rol proveedor requiere un mecanismo soportado por Supabase.

## Límites

El refactor debe confirmarse con el linter alojado y una llamada RPC autenticada después de aplicar la migración. No sustituye la auditoría CRUD completa de todas las tablas ni la validación E2E con cuentas y datos representativos. La Etapa 7 continúa abierta.
