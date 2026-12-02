# Revisión de seguridad — RPC de importación diaria

**Fecha:** 2026-12-02  
**Proyecto:** Panama Retail Intelligence  
**Estado:** refactor aplicado en Supabase y verificado mediante catálogo, asesor de seguridad y prueba transaccional autenticada con ROLLBACK.

## Diseño aplicado

La importación diaria necesita privilegios elevados para insertar en una transacción el hecho diario y su snapshot inmutable, mientras conserva RLS en las tablas. La migración remota `private_daily_sales_import_rpc` mueve la implementación `SECURITY DEFINER` a `private.pri_import_daily_sales_observation` y conserva el endpoint público como wrapper `SECURITY INVOKER`.

El wrapper conserva nombre y firma. El cliente Streamlit continúa llamando `supabase.rpc("pri_import_daily_sales_observation", ...)`; no requiere cambios de contrato.

La implementación privada mantiene `search_path` vacío, propietario `postgres`, validación de `auth.uid()`, permisos `imports.create` y `sales.create`, tenant, estado y propietario de importación, período declarado, producto de la sucursal y límites de filas y valores. PUBLIC y anon no reciben EXECUTE. El esquema `private` no está expuesto por el endpoint PostgREST utilizado.

## Evidencia de verificación alojada

- Catálogo: función pública `prosecdef=false`, privada `prosecdef=true`; ambas propiedad de `postgres` y con `search_path` vacío.
- Privilegios: `authenticated` y `service_role` tienen EXECUTE; `anon` no tiene EXECUTE.
- Asesor Supabase: desapareció `authenticated_security_definer_function_executable`; permanece el aviso independiente de protección de contraseñas filtradas.
- Prueba transaccional: dos tenants y dos sucursales sintéticas; un Owner autenticado llamó al wrapper público. Se insertó un hecho de ventas diarias y su snapshot de procedencia (1/1). Se ejecutó `ROLLBACK`.
- Verificación posterior: cero filas de prueba persistidas en Auth, organizaciones, sucursales, ventas o snapshots.
- CI: Python, construcción de imagen, PostgreSQL 17 y pgTAP aprobaron, incluida la prueba de 24 assertions del RPC y la prueba de índices FK.

## Hallazgo independiente: defaults del rol proveedor

Los defaults del rol `supabase_admin` en `public` todavía incluyen grants a anon/authenticated. La sesión de migración disponible ejecuta como `postgres`, no es miembro de `supabase_admin` y no puede cambiar esos default ACL. No se encontraron funciones actuales de aplicación propiedad de `supabase_admin` con EXECUTE efectivo para anon/authenticated. La mitigación es crear objetos de aplicación bajo `postgres` y verificar propietario y ACL en cada migración. Resolver los defaults del rol proveedor requiere un mecanismo soportado por Supabase.

## Límites

Este refactor cierra el hallazgo de exposición del RPC privilegiado en el esquema API público. No sustituye la auditoría CRUD completa de todas las tablas ni la validación E2E del workspace con datos operativos representativos.

La Etapa 7 continúa abierta. No habilita pronósticos comerciales ni certifica la precisión del motor.
