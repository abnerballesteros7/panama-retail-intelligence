# Arquitectura de recuperación CSV por fila

**Fecha:** 2026-12-04  
**Estado:** propuesta técnica; no implementada ni aplicada a Supabase.

## 1. Decisión

`csv_imports` seguirá siendo el resumen de cada ejecución. Se propone una tabla hija `public.csv_import_rows` como libro durable de procedencia por fila fuente. Una fila CSV puede pertenecer a una unidad transaccional; para ventas POS, todas las líneas del mismo ticket comparten `unit_key` y solo se marcan comprometidas si el ticket completo se guardó.

La tabla por sí sola no habilita reintentos seguros. Cada escritura de negocio y su detalle de procedencia deben confirmarse en la misma transacción PostgreSQL. Hasta que todos los tipos tengan ese contrato, PRI debe seguir fallando de forma segura y exigiendo conciliación manual.

## 2. Hallazgos verificados en el código

- `csv_imports` conserva estado global, contadores y hasta 100 detalles de error; no hay trazabilidad durable de cada fila.
- El hash SHA-256 por sucursal/tipo evita reejecutar el mismo archivo. PR #216 clasifica archivos previos completados como duplicados, parciales/fallidos como recuperación requerida y estados desconocidos como intervención manual; siempre omite escrituras.
- `daily_sales` ya tiene `daily_sales_import_observations` y un RPC que guarda el hecho y su snapshot de procedencia atómicamente, con unicidad por importación/fila y por importación/producto/fecha.
- `individual_sales` agrupa líneas por `external_id` y guarda ticket + líneas con un RPC atómico, pero aún no los vincula a `csv_imports` ni a filas fuente.
- `products`, `inventory` y `price_history` usan actualmente escrituras PostgREST por lotes y fallback por fila; no registran procedencia por fila en la misma transacción.
- El upsert de inventario reemplaza valores absolutos. Repetirlo después de cambios posteriores podría sobrescribir stock legítimo; necesita control de versión/estado o conciliación.
- `error_details` está limitado a 100 entradas y no es un registro completo de rechazos.

## 3. Modelo de datos propuesto

### 3.1 `public.csv_import_rows`

| Campo | Propósito |
| --- | --- |
| `id` | ID de procedencia. |
| `import_id`, `supermarket_id` | Importación padre y sucursal; FK compuesta a `csv_imports(id, supermarket_id)`. |
| `source_row_number` | Número de fila CSV (encabezado = 1). |
| `unit_key` | Unidad transaccional dentro de la importación; agrupa líneas de ticket. |
| `row_fingerprint` | SHA-256 de valores validados canonizados; no guarda CSV bruto. |
| `business_key` | SKU o external_id saneado, si existe; nunca sustituye validación tenant. |
| `status` | `pending`, `processing`, `committed`, `rejected`, `unknown`. |
| `target_table`, `target_record_id` | Tabla e ID destino confirmados; ID como texto para PK heterogéneas. |
| `target_metadata` | JSON limitado a IDs no sensibles (p.ej. sale_id/sale_item_id). |
| `error_code`, `error_message` | Error normalizado y sanitizado; nunca SQL, secretos o fila bruta. |
| `attempt_number`, `recovery_of_row_id` | Número de intento y vínculo a la fila original. |
| `created_at`, `updated_at`, `committed_at` | Trazabilidad temporal. |

Restricciones/seguridad:

- FK compuesta `(import_id, supermarket_id) -> csv_imports(id, supermarket_id)`, `ON DELETE RESTRICT`.
- `UNIQUE(import_id, source_row_number)`; índice `(import_id, status, source_row_number)`.
- FK autorreferente `recovery_of_row_id -> csv_import_rows(id)`, `ON DELETE RESTRICT`; el RPC valida mismo tenant y tipo.
- CHECKs de estados, rangos, longitudes y fingerprint hexadecimal de 64 caracteres.
- RLS habilitado; SELECT con `can_access_supermarket` + `imports.read`; sin INSERT/UPDATE/DELETE directo para `authenticated` y sin privilegios para `anon`. Escrituras mediante RPCs controlados.
- Los datos de destino los calcula la base; el cliente no puede declarar `committed`, `target_table`, `target_record_id` ni `created_by`.

La fila es unidad de evidencia, no necesariamente unidad de transacción. En tickets POS, todas las filas de un `unit_key` se bloquean y cambian de estado juntas.

### 3.2 Linaje de importación

Añadir a `csv_imports` una referencia nullable `recovery_of_import_id` a otra importación, con `ON DELETE RESTRICT`. Cada recuperación crea una nueva importación; nunca sobrescribe ni borra la original. Cada detalle nuevo apunta a su fila original.

El hash de archivo existente se mantiene. El nuevo intento usa su propio hash. Solo son elegibles filas originales `rejected` o `pending` sin un intento posterior comprometido. Cualquier estado ambiguo se convierte en `unknown` y bloquea la repetición automática.

### 3.3 Sin almacenar el CSV bruto

Los archivos hoy se procesan en memoria. El diseño conserva fingerprint, número de fila, claves permitidas y resultado, no el contenido original. Por eso el usuario autorizado debe volver a aportar el archivo fuente/corregido y el servidor debe demostrar la correspondencia con los detalles originales.

La correspondencia no puede depender solo del número de fila. Debe combinar fingerprint canónico, clave de negocio si existe y ordinal de ocurrencia para distinguir filas idénticas. Si hay ambigüedad (duplicados idénticos sin clave estable, archivo modificado sin correspondencia demostrable), se detiene y se solicita conciliación manual. No incluir datos personales en fingerprints visibles ni errores.

## 4. Contrato de escritura por tipo

| Tipo | Unidad atómica | Destino a enlazar | Regla de recuperación |
| --- | --- | --- | --- |
| `products` | Una fila | `products.id` | Crear solo si no fue comprometida y SKU/clave siguen disponibles; SKU vacío requiere fingerprint + ocurrencia y control de duplicados. |
| `daily_sales` | Una fila | Observación de procedencia + hecho diario | Extender el RPC existente para insertar el detalle en la misma transacción y respetar unicidad actual. |
| `inventory` | Una fila/producto | `inventory.id` + movimiento relacionado | No repetir upsert absoluto a ciegas; usar versión/estado esperado o clave idempotente de movimiento. Si el stock cambió después, conciliar. |
| `prices` | Una fila | `price_history.id` | Insertar historial y detalle en una transacción; clave idempotente de fila. |
| `individual_sales` | Ticket completo | `sales.id` + cada `sale_items.id` | RPC inserta ticket, líneas y todos los detalles juntos; conflicto de external_id requiere duplicate/conciliación, no éxito silencioso. |

Cada RPC debe verificar actor autenticado, permisos `imports.create` y permiso de dominio, sucursal/producto, importación padre `processing`, actor y tenant. Debe bloquear la unidad y guardar dato de negocio + destino + detalle en una transacción. Un error revierte el grupo. Las funciones privadas SECURITY DEFINER fijan `search_path = ''`, revocan PUBLIC/anon y usan wrapper SECURITY INVOKER cuando corresponda.

## 5. Máquina de estados

- `pending -> processing -> committed`: escritura confirmada.
- `pending -> processing -> rejected`: rechazo conocido sin escritura persistida.
- `processing -> unknown`: resultado incierto (p.ej. conexión perdida); no reintentar hasta consultar la procedencia transaccional.
- `rejected -> processing`: solo en un nuevo intento enlazado, tras validar correspondencia y adquirir bloqueo.
- `committed` es terminal e inmutable.
- `unknown` se resuelve consultando procedencia/destino; si no puede probarse, revisión manual.

El estado global de `csv_imports` se deriva de las unidades: completed cuando todas se comprometieron sin rechazos; partial cuando hay compromisos y rechazos; failed si ninguna se comprometió y hay rechazos; processing mientras existan unidades activas o desconocidas. El estado global no autoriza por sí solo una repetición.

## 6. Plan y criterios de aceptación

1. Migración aditiva: tabla, FK, índices, RLS/grants y linaje; pgTAP para permisos, aislamiento multi-tenant, inmutabilidad, constraints y borrado restringido. No aplicar en producción sin autorización explícita.
2. RPCs transaccionales por familia: ventas diarias/precios/productos; inventario con control de concurrencia; tickets agrupados.
3. Orquestador Python: crear unidades, llamar RPCs, reconciliar estados; no inferir éxito desde excepciones o contadores locales. Leer errores desde detalle durable, no desde el límite de 100.
4. UI de recuperación: mostrar filas elegibles, crear intento enlazado, comparar fingerprints/ocurrencias y bloquear ambigüedad.
5. Pruebas sintéticas: fallo antes/durante/después de commit, timeout ambiguo, reintentos concurrentes, ticket multi-línea, SKU nulo, filas idénticas/reordenadas, inventario modificado después, aislamiento tenant y ausencia de duplicados.

Aceptación antes de activar recuperación: cada tipo demuestra en PostgreSQL que negocio + procedencia se confirman/revierten juntos; repetir no duplica filas comprometidas; dos recuperaciones concurrentes no escriben dos veces; RLS bloquea otros tenants; los estados inciertos fallan de forma segura.

## 7. Estado actual

- PR #216 previene la reejecución ciega de archivos repetidos; no implementa recuperación por fila.
- El único snapshot por fila actual es el de ventas diarias.
- Esta tabla no existe todavía; no se creó migración ni se ejecutó cambio alguno en Supabase.
- El diseño debe validarse contra el esquema real y pruebas pgTAP antes de desplegarse.


## 8. Refinamientos requeridos antes de escribir la migración

La revisión de las migraciones existentes añade estas condiciones al diseño:

- **Inventario:** ya existe `inventory_movements`; sus triggers calculan `stock_before/stock_after` y reflejan el movimiento en `inventory`. La recuperación no debe escribir directamente en `inventory` ni crear un segundo ledger. La implementación debe vincular cada movimiento CSV a su fila de importación mediante una FK nullable y una clave única de idempotencia. Un RPC debe bloquear el inventario, comparar el stock esperado capturado al validar/planificar la recuperación y rechazar si cambió; solo entonces calcula el delta e inserta un movimiento `adjustment` con referencia de importación. La escritura del movimiento y el estado `committed` de procedencia deben quedar en la misma transacción. Si el producto no tiene fila de inventario, la creación de saldo inicial también debe estar cubierta por el mismo contrato.
- **Tickets POS:** el RPC actual `pri_import_sale_with_items` no recibe `import_id` ni números/IDs de filas fuente, y ante `external_id` duplicado devuelve `sale_id: 0` sin evidencia vinculada a la importación. La nueva firma debe recibir la unidad de ticket y sus filas, validar que todas pertenecen al mismo `unit_key`, insertar ticket, líneas y procedencia de todas las filas de forma atómica, y devolver IDs destino verificables. El conflicto de ticket existente debe resolverse consultando procedencia verificable; no puede contarse como importación exitosa ni marcarse como fila rechazada si la escritura previa pudo haber ocurrido.
- **Ventas diarias:** el RPC actual guarda el hecho y `daily_sales_import_observations` atómicamente, pero aún no escribe `csv_import_rows`. Debe extenderse para que ambas evidencias queden en la misma transacción. Una fila de recuperación debe apuntar al detalle original; la unicidad existente por importación/fila y por importación/producto/fecha debe mantenerse.
- **Inventario y escrituras ambiguas:** un timeout después de enviar una RPC no demuestra que la transacción haya fallado. El cliente debe consultar por la clave idempotente de la fila/unidad antes de clasificarla como `unknown`; nunca convertir una excepción de red directamente en `rejected`.
- **Concurrencia de recuperación:** bloquear únicamente la fila hija no basta si dos nuevos imports intentan recuperar la misma fila original. El RPC de reclamación debe bloquear la fila original (y todas las filas de una unidad ticket en orden determinista), verificar que no exista un intento descendiente comprometido ni uno activo, y crear/reclamar la nueva tentativa dentro de la misma transacción. Los bloqueos y comprobaciones deben cubrir el tenant y el tipo de importación.
- **Privacidad de fingerprints:** SHA-256 de una fila con valores predecibles no anonimiza esos valores frente a ataques de diccionario. Los fingerprints no deben exponerse a roles de usuario ni a logs; usar una clave HMAC gestionada del lado servidor si se necesita comparar filas con campos potencialmente sensibles, y documentar rotación/versión de clave. Los campos de error y claves de negocio deben tener allowlist y límites estrictos.
- **Filas idénticas y reordenadas:** fingerprint + ordinal solo es fiable si el ordinal se calcula sobre el conjunto completo de ocurrencias idénticas y el archivo se normaliza con una versión de canonización identificada. Si la correspondencia no es única o la versión del normalizador no coincide, detener recuperación y exigir conciliación manual.

Estos refinamientos son bloqueantes para la migración/RPC, no trabajo que deba resolverse con una tabla genérica. La aceptación debe probar el commit conjunto de hecho + ledger + procedencia y la recuperación concurrente de la misma fila/unidad.
