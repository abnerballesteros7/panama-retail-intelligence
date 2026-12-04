# Integridad y recuperación de importaciones CSV

**Actualizado:** 2026-12-04  
**Estado:** procedencia transaccional por fila implementada para los cinco tipos de importación; recuperación automática todavía deshabilitada/no implementada.

## 1. Estado verificado en `main`

La PR #226 incorporó los escritores transaccionales y la PR #227 alineó los nombres locales de las siete migraciones con las versiones ya registradas en Supabase. Las migraciones están aplicadas en el proyecto de producción y el pipeline posterior a la fusión de #227 terminó correctamente.

La tabla `public.csv_import_rows` existe, tiene RLS y conserva metadatos de procedencia (no el contenido bruto del CSV). La clave única `(import_id, source_row_number)` impide duplicar la evidencia de una fila dentro de una misma importación.

Los cinco tipos tienen rutas de escritura con RPC atómico que guarda el dato de negocio y su procedencia en la misma transacción:

| Tipo | RPC | Unidad transaccional | Evidencia destino |
|---|---|---|---|
| `products` | `pri_import_product_with_provenance` | Una fila | `products.id` |
| `daily_sales` | `pri_import_daily_sales_observation` | Una fila | Hecho diario y observación |
| `inventory` | `pri_import_inventory_snapshot` | Una fila/producto | Inventario y movimiento de ajuste |
| `prices` | `pri_import_price_with_provenance` | Una fila | `price_history.id` |
| `individual_sales` | `pri_import_sale_with_provenance` | Ticket completo | `sales.id` para todas sus filas |

Los RPC validan actor, importación, sucursal y permisos; las funciones privadas sensibles son SECURITY DEFINER con `search_path` vacío y los wrappers públicos son SECURITY INVOKER. La importación POS mantiene todas las líneas de un ticket dentro de una transacción.

## 2. Qué protege hoy el sistema

- La carga repetida del mismo archivo se detiene mediante el hash de archivo y la restricción única existente.
- Una importación previa `completed` se clasifica como duplicada.
- Una importación previa `partial` o `failed` requiere conciliación; no se vuelve a ejecutar automáticamente.
- Estados `processing`, `pending` o desconocidos requieren intervención manual.
- Cada escritura confirmada por los RPC queda vinculada a su fila de origen y devuelve un identificador destino estable.
- La importación de inventario ya no depende de un upsert genérico: el snapshot se registra como movimiento de ajuste.

Esto ofrece idempotencia para repetir llamadas a los RPC de la misma importación/fila o ticket. **No equivale a un flujo completo de recuperación de archivos parciales.**

## 3. Bloqueos restantes para recuperación automática

1. **Rechazos durables:** los RPC actuales registran la procedencia de filas comprometidas. La aplicación conserva errores de validación/escritura en el resumen `csv_imports`, limitado a 100 detalles; todavía no existe un registro durable completo de cada fila rechazada.
2. **Resultado ambiguo:** los escritores Python capturan excepciones de RPC. Si se pierde la respuesta después de un commit, el cliente debe reconciliar leyendo el ledger antes de contar la fila como fallida. No debe inferir rollback a partir de una excepción de red.
3. **Linaje de reintentos:** falta un contrato de recuperación que cree un nuevo intento enlazado al original y reclame filas/unidades de forma transaccional.
4. **Concurrencia entre recuperaciones:** falta bloquear la fila/unidad original y demostrar que no hay otro intento activo o comprometido.
5. **Correspondencia de archivos:** no se almacena el CSV bruto ni existe todavía un fingerprint HMAC por fila con versión de canonización y ordinal de ocurrencia. Si el usuario vuelve a cargar un archivo corregido/reordenado, la correspondencia debe demostrarse; de lo contrario se exige conciliación manual.
6. **Tickets POS:** la unidad de recuperación debe ser el ticket completo, nunca líneas individuales.
7. **Inventario:** una recuperación debe comprobar el estado esperado y no aplicar un snapshot antiguo sobre movimientos posteriores.

## 4. Reglas de seguridad no negociables

- Nunca repetir automáticamente un archivo `partial`, `failed`, `processing` o de estado desconocido.
- Nunca marcar como rechazada una fila solo porque el cliente recibió una excepción; primero reconciliar el ledger.
- Nunca volver a escribir filas `committed`.
- Nunca dividir un ticket POS entre intentos.
- Nunca sobrescribir movimientos de inventario posteriores.
- Mantener RLS, aislamiento por sucursal/tenant y permisos de dominio.
- No exponer fingerprints, secretos, contenido CSV ni detalles SQL en UI o logs.
- Si la correspondencia de filas no es inequívoca, detener y pedir conciliación manual.

## 5. Próximo plan de implementación

1. Añadir consultas de reconciliación por `import_id` y filas/unidades, con tests de respuesta perdida antes/después del commit.
2. Hacer que el orquestador derive los conteos de filas confirmadas del ledger, no solo de contadores en memoria.
3. Persistir resultados rechazados/ambiguos con un contrato seguro, sin permitir escrituras directas del cliente.
4. Diseñar linaje y reclamación concurrente de intentos de recuperación.
5. Añadir fingerprint HMAC/canonización solo con gestión segura de claves y sin exponerlos a usuarios.
6. Implementar UI de conciliación y recuperación después de superar pruebas pgTAP de tenant, concurrencia, rollback, ticket completo e inventario cambiado.

## 6. Evidencia y límites

- CI de la PR #227: Python, build de imágenes, PostgreSQL 17 y pgTAP completados con éxito en el commit fusionado.
- Supabase: siete migraciones aplicadas; la tabla de ledger está presente y protegida con RLS.
- No se ha ejecutado una importación integral con un archivo real de un supermercado ni una conciliación comercial de ventas/inventario/precios.
- Las pruebas automatizadas usan fixtures sintéticos; no prueban la conciliación con exportaciones reales.
- No se debe declarar recuperación automática lista hasta cumplir todos los criterios anteriores.

**Conclusión:** la capa atómica de escritura y procedencia ya está implementada para los cinco tipos. El siguiente bloque es reconciliación fiable de resultados ambiguos y recuperación con linaje/concurrencia. La protección actual de duplicados permanece activa mientras tanto.
