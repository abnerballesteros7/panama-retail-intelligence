# Stage 7.12 — Diseño de evidencia histórica de disponibilidad y quiebres

**Fecha:** 1 de diciembre de 2026  
**Estado:** diseño; no modifica esquema, datos, RLS ni pronósticos.  
**Objetivo:** definir cuándo PRI puede clasificar una fecha de producto/sucursal como afectada por quiebre de inventario y cuándo debe conservarla como desconocida.

## 1. Decisión principal

Un saldo de inventario igual a cero, una salida que deja el saldo en cero o una venta diaria baja **no prueban por sí solos** que el producto estuvo agotado durante todo un día.

La tabla `inventory` es una fotografía del saldo actual. `inventory_movements` conserva movimientos y marcas de tiempo desde que el ledger comenzó a capturarlos, pero no demuestra disponibilidad en anaquel, exactitud del saldo, continuidad del registro ni duración del quiebre. Las importaciones y ajustes se reflejan como movimientos de ajuste y pueden no describir el momento real en que el producto quedó disponible.

Por tanto:
- Los movimientos que dejan `stock_after = 0` son **señales candidatas**, no quiebres confirmados.
- El siguiente movimiento positivo no prueba por sí solo la hora exacta de reposición física.
- No se reconstruye disponibilidad anterior al inicio verificable del ledger.
- No se convierte un día sin evidencia de stock en un día disponible.
- El motor conserva `possible_stockout` como bloqueador; ninguna evidencia aún habilita pronósticos automáticamente.

## 2. Hechos que deben distinguirse

Para cada sucursal, producto e intervalo temporal:

1. **Disponible confirmado:** una fuente confiable demuestra disponibilidad positiva durante todo el intervalo comercial requerido.
2. **Quiebre confirmado:** una fuente confiable demuestra inventario no disponible durante un intervalo con inicio y fin o una observación puntual inequívoca.
3. **Quiebre posible / señal:** el ledger o una fuente indirecta sugiere agotamiento, pero no acredita disponibilidad física ni duración.
4. **Desconocido:** no existe evidencia suficiente para determinar disponibilidad.
5. **No surtido:** el historial aprobado de surtido establece que el producto no se ofrecía en esa sucursal.

Estos estados no son intercambiables. En particular, desconocido no equivale a disponible y no surtido no equivale a quiebre.

## 3. Jerarquía de fuentes

Evaluar cada fuente por alcance, frecuencia, semántica, integridad y trazabilidad. No mezclar fuentes contradictorias sin revisión.

1. **Observaciones POS/ERP de disponibilidad** con timestamps, sucursal, SKU, saldo y semántica documentada (incluyendo si el saldo representa tienda, bodega o anaquel).
2. **Conteos físicos / escaneos de anaquel** con hora, ubicación, actor/dispositivo y resultado explícito.
3. **Eventos operativos de agotado/reposición** emitidos por sistemas de tienda, con origen y timestamps auditables.
4. **Libro `inventory_movements`** como señal de movimiento contable de stock, no como prueba de presencia física.
5. **Declaración manual documentada** enviada y aprobada por una persona distinta del remitente.

Un CSV que incluya `stockout=true`, un hash SHA-256 o una declaración del uploader no se vuelve confiable por ese solo hecho. La validación estructural y la aprobación interna no autentican el sistema de origen.

## 4. Granularidad temporal y reglas diarias

- Los eventos deben conservar timestamps originales con zona/offset o una zona de origen explícita. La normalización de fecha comercial usa `America/Panama`.
- Para afirmar un quiebre confirmado se necesita evidencia que identifique producto, sucursal, estado no disponible y momento observado o intervalo válido.
- Para afirmar disponibilidad confirmada durante un día completo se necesita una fuente cuya frecuencia y semántica cubran continuamente ese día; una sola lectura positiva no basta.
- Cualquier intervalo confirmado de indisponibilidad que intersecte un día operativo/surtido clasifica ese día como censurado por quiebre para el baseline actual.
- Un evento puntual de stock cero sin duración puede clasificar el día como posible quiebre, pero no se debe inventar la hora de inicio o fin.
- Si hay huecos entre observaciones, esos huecos permanecen desconocidos salvo que el contrato de la fuente demuestre captura continua.
- Eventos duplicados, timestamps inválidos, intervalos invertidos, solapamientos contradictorios o referencias fuera de sucursal deben fallar cerrados.

## 5. Uso conservador de `inventory_movements`

La implementación actual registra `movement_type`, `quantity_delta`, `stock_before`, `stock_after`, `created_at`, motivo, referencia y actor. El ledger es append-only y mantiene el saldo de `inventory` en la misma transacción.

Puede usarse para:
- identificar el primer momento registrado en que el saldo contable llegó a cero;
- localizar señales de reposición posteriores;
- medir desde qué fecha existe historial de movimientos verificable;
- contrastar eventos de POS o conteos físicos.

No puede usarse por sí solo para:
- afirmar que el anaquel quedó vacío exactamente cuando el saldo contable llegó a cero;
- demostrar que el producto estuvo disponible entre dos movimientos;
- inferir stockouts antes del inicio del ledger;
- reconstruir una serie histórica completa a partir del saldo actual;
- inferir demanda perdida o unidades no vendidas.

Los movimientos automáticos de ajuste por importación/cambio directo de `inventory` deben conservarse diferenciados de eventos POS o conteos físicos. No atribuirles semántica de venta o disponibilidad física.

## 6. Contrato lógico propuesto

Cada observación/evento futuro debe conservar, como mínimo:

- `organization_id`, `supermarket_id`, `product_id`;
- `observed_at` y, cuando aplique, `interval_start` / `interval_end`;
- `availability_status`: `available`, `unavailable`, `unknown`;
- `observation_kind`: `pos_inventory_snapshot`, `physical_count`, `shelf_scan`, `stockout_event`, `inventory_ledger_signal`, `manual_attestation`;
- `source_category`, `source_reference`, identificador de sistema/lote y versión del formato;
- actor/dispositivo o identidad de integración, cuando exista;
- digest del contenido original, tamaño, número de fila y metadata de validación;
- estado de revisión, revisor distinto del remitente, motivo y evento de aprobación;
- versión/corrección/supersesión sin borrar la evidencia anterior.

Los intervalos deben tener convención explícita. Se recomienda inicio inclusivo y fin exclusivo en persistencia; el adaptador convertirá de forma explícita a la semántica diaria inclusiva del contrato de cobertura existente.

## 7. Integración con cobertura de PRI Intelligence

El contrato actual `classify_daily_coverage` acepta `stockout_dates` y marca esas fechas `possible_stockout`, bloqueando el baseline. El siguiente adaptador debe:
- leer solo evidencia aprobada y vigente usando cliente autenticado + RLS;
- comprobar tenant, sucursal, producto, fuente, versión, aprobación y digest;
- clasificar días como `confirmed_stockout`, `possible_stockout`, `confirmed_available` o `unknown_availability` en un contrato nuevo;
- mapear de forma conservadora quiebres confirmados y posibles al bloqueador actual `stockout_dates`;
- no asumir disponibilidad en días sin eventos;
- exigir cobertura temporal suficiente para distinguir no-stockout de desconocido;
- mantener `forecast_eligible=false` hasta integrar y probar la nueva evidencia con ventas, calendario y surtido aprobados.

No se habilitará la capacidad de pronóstico de PRI AI en esta etapa.

## 8. Seguridad, correcciones y operación

- Todas las lecturas/escrituras ordinarias deben respetar RLS y permisos por sucursal.
- Las claves compuestas deben impedir referencias cruzadas de organización/sucursal/producto.
- El cliente no podrá establecer actor, revisor, estado aprobado ni timestamps de auditoría.
- La evidencia aprobada será inmutable; correcciones y revocaciones generarán eventos/versiones nuevas.
- Se requiere separación de funciones: remitente y revisor no pueden ser la misma persona.
- Evitar service-role para flujos de clientes.
- No aplicar migraciones a Supabase Principal. Primero implementar fixtures aislados PostgreSQL 17/pgTAP y pruebas de tenant/RLS.

## 9. Secuencia de entrega

1. Aprobar este contrato y definir fuentes reales disponibles en un piloto autorizado.
2. Definir CSV/API por tipo de fuente sin permitir que el uploader se auto-certifique.
3. Diseñar tablas, claves tenant, constraints, índices, políticas RLS y grants en una migración revisable.
4. Añadir pruebas PostgreSQL 17/pgTAP para aislamiento, inmutabilidad, aprobación, correcciones y límites de timestamps.
5. Implementar validadores y adapter autenticado con paginación y fail-closed.
6. Conectar el adapter al contrato de cobertura y probar solapamientos, huecos y días parciales.
7. Mantener forecast bloqueado hasta validar disponibilidad y cobertura con datos autorizados de un piloto.

## 10. Fuera de alcance

Este documento no crea tablas ni permisos, no modifica `inventory_movements`, no consulta datos de clientes, no ejecuta migraciones, no cambia el motor de pronóstico y no declara a PRI listo para producción.
