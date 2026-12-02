# Revisión de seguridad — RPC de importación diaria

**Fecha:** 2026-12-02  
**Proyecto:** Panama Retail Intelligence  
**Estado:** revisión del código y del estado alojado completada; pruebas de regresión ampliadas en esta rama. No se modificó producción.

## Alcance

Se revisó `public.pri_import_daily_sales_observation(bigint,bigint,bigint,date,numeric,numeric,integer)`, su migración `20261201235900_daily_sales_import_provenance.sql`, la prueba pgTAP `32_daily_sales_import_provenance.sql` y los privilegios efectivos del proyecto Supabase alojado.

## Hallazgos del RPC

La función alojada fue verificada con estas propiedades:
- Propietario: `postgres`.
- `SECURITY DEFINER`: habilitado.
- `search_path`: vacío.
- `anon`: sin EXECUTE.
- `authenticated`: EXECUTE explícito.
- `service_role`: EXECUTE.
- No existe EXECUTE concedido a `PUBLIC`.

El uso de `SECURITY DEFINER` es deliberado porque la función escribe en tablas con controles RLS. Por eso la autorización explícita dentro de la función es obligatoria. La implementación actual:
1. Rechaza llamadas sin `auth.uid()` y argumentos inválidos.
2. Exige `private.can_access_supermarket()`, `imports.create` y `sales.create` para la sucursal indicada.
3. Bloquea el registro de importación y exige tipo `daily_sales`, estado `processing`, mismo actor autenticado y período declarado.
4. Comprueba que el producto pertenezca a la sucursal.
5. Inserta el hecho diario y su snapshot de procedencia en una sola transacción.
6. Limita el número de fila y rechaza cantidades/importes negativos o no finitos.

No se encontró un bypass de tenant en la función revisada. La conclusión se limita a este RPC; no sustituye la auditoría CRUD completa de todas las tablas.

## Hallazgo de privilegios por defecto

Consulta del catálogo PostgreSQL alojado:
- Los defaults de funciones, tablas y secuencias del rol `postgres` en `public` no conceden privilegios de aplicación a `anon` ni `authenticated`.
- Los defaults del rol proveedor `supabase_admin` en `public` todavía contienen grants a `anon` y `authenticated` para funciones, tablas y secuencias.
- La sesión disponible ejecuta como `postgres`, no es miembro de `supabase_admin` y no puede modificar sus default ACL.
- La consulta de funciones actuales no encontró funciones del esquema `public` propiedad de `supabase_admin` con EXECUTE efectivo para `anon` o `authenticated`.

Esto es una brecha de configuración futura, no evidencia de una función pública vulnerable existente. Hasta que Supabase permita remediar los defaults del rol proveedor, las migraciones de aplicación deben crear objetos bajo el rol controlado `postgres`, nunca asumir que una migración ejecutada bajo `supabase_admin` hereda defaults seguros, y verificar propietario y ACL de cada objeto nuevo.

El endurecimiento aplicado por el PR #85 revocó privilegios directos de `authenticated` sobre las secuencias existentes de `public` y los defaults de secuencias del rol `postgres`. No cambia los defaults de `supabase_admin`.

## Pruebas añadidas en esta rama

La prueba pgTAP del RPC amplía su cobertura para verificar:
- `SECURITY DEFINER`, `search_path` vacío y propietario controlado.
- Ausencia de EXECUTE para `PUBLIC` y `anon`.
- Ausencia de escrituras directas autenticadas sobre el snapshot inmutable.
- Denegación a Employee aunque tenga acceso de lectura a la sucursal, porque carece de `imports.create` y `sales.create`.
- Se mantienen las pruebas existentes de actor, período, estado, producto, duplicados, inmutabilidad y aislamiento cross-tenant.

Todas las pruebas usan fixtures aislados y `ROLLBACK`; no escriben datos de prueba en Supabase alojado.

## Estado de Etapa 7

La Etapa 7 continúa abierta. Esta revisión cierra únicamente el análisis puntual del RPC y fortalece su regresión automatizada. No cierra la auditoría global de RLS, la validación con datos POS/ERP reales, la integración del flujo de artefactos, la evaluación comercial de pronósticos ni la validación operativa integral.
