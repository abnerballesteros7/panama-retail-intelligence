# Integridad y recuperación de importaciones CSV

**Actualizado:** 2026-12-05  
**Estado verificado al 2026-12-05:** PR #244 está fusionada en `main` (commit `e93f389c499ea43b8480b97dc33c807a1d35c01e`). CI de la cabeza y CI post-merge aprobaron Python, auditoría de dependencias, escaneo de secretos, build de producción, PostgreSQL 17 aislado y pgTAP, incluidas las pruebas de baseline, replay seguro y concurrencia de dos sesiones. La recuperación sigue sin habilitarse en producción: las migraciones de recuperación aún requieren autorización explícita y falta validar con exportaciones reales autorizadas de supermercado.

## 1. Estado verificado en `main`

La PR #226 incorporó los escritores transaccionales, la PR #227 alineó los nombres locales de las siete migraciones, la PR #231 añadió resultados durables `rejected`/`unknown`, la PR #236 añadió linaje de intentos y la PR #237 hizo que los conteos finales se deriven del ledger. Las migraciones de la capa de procedencia/HMAC previas a PR #236 están aplicadas en producción; las migraciones de linaje aún no están aplicadas.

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
3. **Linaje de reintentos:** PR #236 ya crea un intento hijo enlazado al original y reclama un intento único bajo bloqueo transaccional. Falta reclamar las filas/unidades del archivo corregido.
4. **Concurrencia entre recuperaciones:** falta bloquear la fila/unidad original y demostrar que no hay otro intento activo o comprometido.
5. **Correspondencia de archivos:** PR #233 implementó HMAC-SHA256 en PostgreSQL con clave aleatoria de 256 bits en Vault. El mensaje firmado incluye versión, sucursal, tipo y payload canónico del destino. Los tickets POS comparten huella de ticket completo y ocurrencia; filas idénticas se distinguen con `fingerprint_occurrence`. La migración está aplicada en producción y la clave no se expone. La correspondencia server-side de archivos corregidos/reordenados aún no está implementada.
6. **Tickets POS:** la unidad de recuperación debe ser el ticket completo, nunca líneas individuales.
7. **Inventario:** PR de cierre añade baseline inmutable por producto/importación, movimiento exacto nullable para delta cero, versión inicial/posterior y replay solo si la versión actual sigue exactamente en baseline. El cotejo de filas ya comprometidas exige que la versión actual siga en la versión posterior registrada.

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

1. Conciliación de filas y conteos desde ledger implementada en PR #237; los estados ausentes/ambiguos mantienen `processing`.
2. Linaje y reclamación de un intento por original implementados en PR #236; la migración aún no está aplicada en producción.
3. Implementar un cotejador server-side que reciba payloads canónicos, calcule HMAC en PostgreSQL y devuelva solo resultados opacos/source row mapping, sin huellas.
4. Añadir reclamación y transición por fila/unidad, garantizando que tickets POS se reclamen completos.
5. Baseline/versionado de inventario implementado en la rama de cierre: snapshot inicial y replay comprueban la versión bajo bloqueo de fila; movimiento exacto y versión posterior se guardan junto al ledger en la misma transacción.
6. Añadir orquestación Python y UI solo después de probar aislamiento, concurrencia, rollback, archivos reordenados, duplicados, tickets e inventario.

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

**Límite importante:** esto es linaje/reclamación, no recuperación automática. Aún faltan el cotejo server-side de payloads contra HMAC (incluyendo ocurrencias duplicadas), transición/finalización durable de intentos, coordinación de tickets POS completos, guardas de inventario frente a movimientos posteriores, orquestación Python y UI de conciliación. No habilitar reintentos hasta completar y probar esas capas. La PR #236 está fusionada en `main` (commit `13b3e386ef07256cb037ba1ccf7e68428310e099`). La PR #237 también está fusionada (commit `b65a1e9ee7af8a0dd50c2df97d82af67dfe28ba9`); su CI previo a la fusión pasó Python, dependencias, Gitleaks, Docker, PostgreSQL 17 y pgTAP. El CI posterior a #237 debe mantenerse verificado por separado. La migración de linaje sigue sin aplicarse en producción; requiere completar la implementación y validación de recuperación antes de cualquier activación.


## 8. Conciliación final desde ledger implementada en PR #237

La PR #237 deriva los contadores finales de filas `committed` y `rejected` leídas desde `csv_import_rows`, con filtro de importación y sucursal. Las filas `pending`, `processing`, `unknown`, ausentes, con destino incorrecto o con ledger ilegible no se convierten en éxito ni rechazo: mantienen la importación en `processing`. Tras excepciones de orquestación se consulta nuevamente el ledger para resolver la posibilidad de que PostgreSQL haya confirmado el commit aunque la respuesta no haya llegado al cliente. Los tests verifican que el ledger prevalece sobre contadores en memoria.

**Estado de CI posterior a la fusión:** run `47446976984`; Python, auditoría de dependencias, Gitleaks y suite Python completados correctamente. En la última consulta la construcción Docker seguía en ejecución y las etapas PostgreSQL 17/pgTAP estaban pendientes. No declarar el run completo hasta que termine.

**Estado de producción:** no se aplicó la migración de linaje de PR #236 ni se habilitó replay. No se realizaron escrituras de negocio en producción.


## 9. Cotejo server-side y finalización durable (PR de cierre en preparación)

La migración `20261205010000_csv_import_recovery_matching_and_finalization` añade dos RPCs públicos `SECURITY INVOKER` con implementación privada `SECURITY DEFINER`:

- `pri_match_csv_import_recovery_rows`: valida actor, sucursal, permisos, intento activo y linaje original/hijo; calcula HMAC dentro de PostgreSQL; compara ocurrencias con filas `committed`; crea procedencia en el import hijo para las filas ya confirmadas y devuelve únicamente números de fila coincidentes y pendientes de replay. No devuelve fingerprints ni material de Vault. Repetir la llamada para filas ya cotejadas es idempotente.
- `pri_finalize_csv_import_recovery`: exige el conjunto completo de números de fila esperado; deriva contadores y estado de `csv_import_rows`; finaliza el intento solo cuando todas las filas tienen estado terminal `committed` o `rejected`. Filas ausentes, `unknown`, `pending` o `processing` mantienen el intento activo.

**Límite deliberado (actualizado en la rama de cierre):** la recuperación de inventario ya no usa `created_at` ni IDs de identidad como watermark. Exige baseline capturado antes de las escrituras, ID exacto del movimiento cuando el delta no es cero, y versión duradera posterior. Delta cero se acredita con baseline/post-version aunque no exista movimiento. La ruta POS exige que el candidato represente el ticket completo mediante un solo grupo de source row numbers y el payload canónico completo; el matcher no divide tickets.

**Límite de integración:** estos RPCs constituyen el contrato de cotejo/finalización y tienen pgTAP previsto en test #49. No activan por sí solos la interfaz ni el replay desde Python. La recuperación automática permanece deshabilitada hasta conectar la orquestación autenticada, comprobar la canonización de los cinco tipos, implementar la guarda de inventario y ejecutar validación con exportaciones reales autorizadas. No aplicar esta migración a producción todavía.


## 10. Implementación de baseline y recuperación de inventario (rama de cierre)

La migración `20261205024458_safe_inventory_csv_recovery` añade:

- `private.pri_csv_import_inventory_baselines`: baseline inmutable por importación/sucursal/producto, con ID de fila de inventario, stock/mínimo y versión duradera inicial.
- `pri_capture_csv_inventory_baseline`: RPC autenticada que valida actor/sucursal/permisos, crea filas de inventario ausentes como cero, bloquea filas en orden estable y registra baseline antes de cualquier snapshot.
- `pri_import_inventory_snapshot`: solo escribe si la versión actual coincide con baseline; inserta el movimiento de ajuste y guarda en `csv_import_rows` el producto, movimiento exacto (nullable para delta cero), versión inicial y versión posterior dentro de la misma transacción.
- El matcher de inventario coteja filas comprometidas solo si la fila destino y la versión posterior siguen intactas. Las filas no comprometidas solo pasan a replay si la versión actual coincide exactamente con el baseline original. Un cambio posterior, borrado/recreación, baseline ausente o evidencia incompleta bloquea la operación.
- La orquestación Python captura baseline antes de escribir, canoniza payloads de inventario y usa el matcher de inventario durante la recuperación.
- `inventory_movements` guarda `csv_import_id`, `csv_source_row_number` y una clave idempotente determinista única por sucursal; una política RLS restrictiva impide que clientes autenticados falsifiquen esos campos en movimientos manuales.
- Las pruebas pgTAP #53 y #54 cubren baseline, movimiento exacto, delta cero, reintento idempotente, payload distinto bajo la misma clave, aislamiento de sucursal, coincidencia por versión, replay sin cambios y una carrera real de dos sesiones con movimiento manual entre matching y replay.

**Estado tras el merge de PR #244 (2026-12-05):** la implementación está integrada en `main`. CI de PR #244 (`47477899032`) y CI post-merge (`47478565555`) completaron con éxito Python, auditoría de dependencias, escaneo de secretos, build de producción, PostgreSQL 17 y pgTAP; Branch Guard post-merge (`47478565589`) también aprobó. Los tests #53 y #54 validan baseline, movimiento exacto, delta cero, idempotencia, aislamiento de sucursal, replay bloqueado por cambios posteriores y carrera real de dos sesiones. El issue no se cierra todavía: falta la aceptación end-to-end con exportaciones reales autorizadas, más la revisión de los escenarios adversariales pendientes de respuesta perdida/reordenamiento/duplicados para los cinco tipos. Las migraciones de recuperación no están aplicadas en Supabase de producción y no se debe aplicar ninguna ni habilitar replay sin autorización explícita.


## 11. Estado consolidado posterior a PR #245 y PR #246 (2026-12-05)

Esta sección prevalece sobre los planes y límites históricos descritos en las secciones anteriores cuando exista contradicción; esas secciones documentan la evolución de la implementación.

### Idempotencia durable de solicitudes

La PR #245 está fusionada en `main` (commit `6b09b62572ffcf1fd40543efdd7cc2ba3f5b5d54`). El claim ahora deriva en PostgreSQL una identidad SHA-256 del manifiesto JSONB canónico, guarda la clave y hashes de candidatos/filas esperadas, y serializa las solicitudes por importación original mediante bloqueo de la fila padre.

- Repetir el mismo manifiesto devuelve el mismo intento e importación hija, incluso después de finalizar.
- El nombre del archivo no cambia la identidad del payload.
- Un payload distinto no puede apropiarse de un intento activo.
- Un payload corregido puede iniciar otro intento únicamente cuando los intentos anteriores son terminales.
- Una respuesta perdida durante el claim puede recuperarse reintentando la misma solicitud.
- Los reintentos terminales devuelven el resultado durable y no vuelven a ejecutar escritores.
- Se valida el acceso al tenant antes de consultar la disponibilidad del intento, evitando filtrar su estado entre sucursales.

La migración `20261205195624_csv_recovery_request_idempotency.sql` forma parte de `main`; no está aplicada en producción.

### Prueba PostgreSQL dedicada

La PR #246 está fusionada en `main` (commit `2f2508f1ce03dc0de70e2b693989a1eb9786a66e`). Añade `tests/database/55_csv_recovery_request_idempotency.sql`, una prueba transaccional con datos sintéticos y `ROLLBACK`, integrada tanto en la imagen Docker de pruebas como en el workflow CI. Sus 12 aserciones cubren claim, reintento canónico, conflicto de payload activo, conciliación de fila ya comprometida, rechazo restante, finalización, retry terminal y ausencia de duplicados.

### CI posterior a la fusión

- [Security and Database Tests post-merge](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/47561040404): **success**, incluyó Python, auditoría de dependencias, Gitleaks, build de producción, PostgreSQL 17 y pgTAP.
- [Branch Guard post-merge](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/47561040346): **success**.

### Estado operativo y límites

La cobertura automatizada sintética de contratos/canonización para los cinco tipos, tickets POS como unidad indivisible, recuperación tras respuesta perdida, reintento terminal, conciliación HMAC, baseline/versionado de inventario e idempotencia SQL está integrada y pasa CI. Esto no equivale a aceptación comercial con exportaciones reales: siguen pendientes los archivos autorizados de supermercado para validar formatos, mapeos y resultados de extremo a extremo.

Las migraciones de recuperación siguen sin aplicarse en Supabase de producción. La UI de recuperación y el replay continúan deshabilitados. No ejecutar migraciones ni activar estas funciones sin autorización explícita del usuario.


## Estado de producción actualizado (2026-12-05)

Las cuatro migraciones de recuperación están aplicadas en Supabase de producción y verificadas. Los IDs generados por Supabase son los que se reflejan en los nombres locales de los archivos SQL. La tabla de intentos tiene RLS y política activa; las funciones privilegiadas permanecen en `private` con `search_path` vacío; los wrappers públicos son `SECURITY INVOKER`; `anon` no tiene EXECUTE. Los triggers de versionado de inventario y bloqueo de `TRUNCATE` están activos.

La PR #248 integró en Streamlit controles de recuperación para importaciones `partial`/`failed` del mismo uploader, con permisos de dominio y comprobación fail-closed de los RPC. En la base actual no hay importaciones parciales/fallidas elegibles; existen dos importaciones de productos completadas y no hay filas en el ledger. La aceptación end-to-end con exportaciones reales autorizadas de los cinco tipos sigue pendiente.
