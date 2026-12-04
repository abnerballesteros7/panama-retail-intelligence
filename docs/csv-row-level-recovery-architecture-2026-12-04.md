# Integridad y recuperación de importaciones CSV

**Actualizado:** 2026-12-05  
**Estado:** procedencia transaccional por fila y persistencia durable de resultados `rejected`/`unknown` implementadas para los cinco tipos. La PR #233 añadió HMAC de filas desde Supabase Vault; recuperación automática completa sigue deshabilitada/no implementada.

## 1. Estado verificado en `main`

La PR #226 incorporó los escritores transaccionales, la PR #227 alineó los nombres locales de las siete migraciones y la PR #231 añadió el registro durable de resultados `rejected`/`unknown`. Las migraciones están aplicadas en el proyecto de producción; la PR #231 pasó Python, PostgreSQL 17 y pgTAP antes de fusionarse.

La tabla `public.csv_import_rows` existe, tiene RLS y conserva metadatos de procedencia (no el contenido bruto del CSV). La clave única `(import_id, source_row_number)` impide duplicar la evidencia de una fila dentro de una misma importación. La migración `20261204213344_durable_csv_import_row_outcomes` está aplicada en producción; su RPC registra resultados rechazados y desconocidos con códigos sanitizados. La migración `20261204224415_import_row_hmac_fingerprints` añade la huella HMAC y ocurrencia. `row_fingerprint`, `fingerprint_key_version` y `fingerprint_occurrence` están activos; las filas históricas no se rellenan retroactivamente.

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

1. **Rechazos y resultados ambiguos:** `private.pri_record_import_row_outcomes` y su adaptador público registran `rejected` y `unknown` en el ledger existente. La función exige actor autenticado, acceso y permiso `imports.create`, importación en `processing` del mismo uploader, lote limitado y códigos de error allowlist. Bloquea la fila padre `csv_imports`, igual que los escritores atómicos, y nunca sobrescribe evidencia terminal. La aplicación registra errores de validación y escritura; si no puede confirmar el registro durable, conserva la importación en `processing`.
2. **Conciliación de escrituras confirmadas:** los escritores Python reconcilian excepciones de RPC contra el ledger. Si se pierde la respuesta después de un commit, solo una procedencia comprometida con tabla e ID destino esperados cuenta como confirmada. La ausencia o ilegibilidad de evidencia se clasifica como `unknown`, nunca como rollback.
3. **Linaje de reintentos:** falta un contrato de recuperación que cree un nuevo intento enlazado al original y reclame filas/unidades de forma transaccional.
4. **Concurrencia entre recuperaciones:** falta bloquear la fila/unidad original y demostrar que no hay otro intento activo o comprometido.
5. **Correspondencia de archivos:** la PR #233 implementa HMAC-SHA256 calculado en PostgreSQL con una clave aleatoria de 256 bits en Supabase Vault. El mensaje firmado incluye versión, sucursal, tipo de importación y payload canónico del registro destino; no almacena CSV bruto ni hashes SHA sin clave. Los tickets POS comparten huella de ticket completo y ocurrencia; las filas idénticas permitidas se distinguen mediante `fingerprint_occurrence`. La migración `20261204224415_import_row_hmac_fingerprints` está aplicada y verificada en producción; el trigger genera fingerprints HMAC y el acceso a Vault permanece bloqueado para clientes. La correspondencia de archivos corregidos/reordenados y la reclamación transaccional aún no están habilitadas.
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
3. Diseñar linaje y reclamación concurrente de intentos de recuperación. La persistencia de resultados `rejected`/`unknown` ya está implementada; no habilitar reintentos automáticos hasta probar el flujo de recuperación.
4. HMAC/canonización de filas implementado con clave Vault versionada; mantener rotación de claves y pruebas de correspondencia como trabajo futuro.
5. Implementar UI de conciliación y recuperación después de superar pruebas pgTAP de tenant, concurrencia, rollback, ticket completo e inventario cambiado.

## 6. Evidencia y límites

- CI de la PR #227 y PR #231: Python, auditoría de dependencias, secret scan, build de imágenes, PostgreSQL 17 y pgTAP completados con éxito.
- Supabase: ocho migraciones de la capa de procedencia/importación aplicadas; la tabla de ledger está presente y protegida con RLS. Verificación posterior: 27/27 tablas públicas con RLS; RPC privado SECURITY DEFINER y wrapper público SECURITY INVOKER; `anon` sin EXECUTE.
- El ledger sigue con 0 filas; no se han realizado escrituras comerciales de prueba en producción.
- PR #233 fusionada: HMAC server-side con Vault, versión 1 y contador de ocurrencia. Migración `20261204224415` aplicada y verificada en producción; CI PostgreSQL 17/pgTAP aprobado. La clave nunca se expone y no se han reescrito filas históricas.
- No se ha ejecutado una importación integral con un archivo real de un supermercado ni una conciliación comercial de ventas/inventario/precios.
- Las pruebas automatizadas usan fixtures sintéticos; no prueban la conciliación con exportaciones reales.
- No se debe declarar recuperación automática lista hasta cumplir todos los criterios anteriores.

**Conclusión:** la capa atómica de escritura, reconciliación de RPC y registro durable de resultados rechazados/desconocidos ya está implementada para los cinco tipos. El siguiente bloque es linaje y reclamación concurrente de intentos de recuperación, además de validar exportaciones reales. La protección actual de duplicados permanece activa mientras tanto.


## 7. Base de linaje implementada en PR #236 (fusionada; migración no aplicada en producción)

La PR #236 añade la tabla `public.csv_import_recovery_attempts` y el RPC `pri_claim_csv_import_recovery` como primera capa de linaje. El RPC bloquea la importación original con `FOR UPDATE`, valida tenant, permisos, uploader, estado `partial`/`failed` y evidencia HMAC de todas las filas comprometidas. Rechaza estados `unknown`/`processing`, imports históricos sin huellas, o imports sin filas pendientes/rechazadas. La restricción parcial permite solo un intento activo `claimed`/`processing`/`unknown` por original.

La función crea un registro hijo `pending` en la misma sucursal y tipo, copia únicamente el período declarado (si existe) y no copia `file_hash`. No copia filas de negocio ni ejecuta replay. La tabla tiene RLS, lectura autenticada autorizada y escrituras solo por funciones privilegiadas.

**Límite importante:** esto es linaje/reclamación, no recuperación automática. Aún faltan el cotejo server-side de payloads contra HMAC (incluyendo ocurrencias duplicadas), transición/finalización durable de intentos, coordinación de tickets POS completos, guardas de inventario frente a movimientos posteriores, orquestación Python y UI de conciliación. No habilitar reintentos hasta completar y probar esas capas. La PR #236 está fusionada en `main` (commit `13b3e386ef07256cb037ba1ccf7e68428310e099`) y su CI posterior a la fusión terminó con éxito: Python, auditoría de dependencias, escaneo de secretos, build de imágenes, PostgreSQL 17 y pgTAP. La migración de linaje sigue sin aplicarse en producción; requiere completar la implementación y validación de recuperación antes de cualquier activación.
