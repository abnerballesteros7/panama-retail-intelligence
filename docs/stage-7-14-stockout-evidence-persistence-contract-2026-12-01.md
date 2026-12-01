# Stage 7.14 — Contrato de persistencia de evidencia histórica de disponibilidad

**Fecha:** 1 de diciembre de 2026  
**Estado:** diseño técnico para implementación; no modifica esquema, datos, RLS, permisos ni pronósticos.  
**Base revisada:** persistencia operativa de Stage 7.7, RPC de envío atómico, adapter de evidencia confiable y clasificador puro de Stage 7.13.

## 1. Objetivo y decisión

Persistir evidencia histórica de disponibilidad por organización, sucursal y producto, reutilizando el ciclo inmutable de lotes y revisión de `operational_evidence_batches`, pero sin forzar eventos temporales dentro de las tablas de calendario o surtido.

La persistencia actual admite únicamente `branch_calendar` y `product_assortment`. La RPC actual valida y persiste exclusivamente filas de esos dos tipos. Por ello, la evidencia de disponibilidad requiere un tercer flujo explícito: `product_availability`.

La implementación debe ser aditiva y compatible:
- No cambiar el significado ni el contrato de los envíos actuales de calendario y surtido.
- No modificar ni reinterpretar `inventory` o `inventory_movements`.
- No usar saldo cero como prueba de quiebre físico.
- No permitir que un archivo, uploader o campo cliente marque un lote como aprobado.
- Mantener `forecast_eligible = false` en todo resultado de disponibilidad hasta completar una integración independiente y validada.

## 2. Modelo de evidencia

### 2.1 Tercer tipo de lote

Ampliar el dominio de `operational_evidence_batches.evidence_kind` para aceptar:
- `branch_calendar`
- `product_assortment`
- `product_availability`

Conservar los atributos y ciclo de vida existentes del lote: organización, sucursal, categoría/referencia de fuente, digest SHA-256, tamaño, cobertura declarada, versión de validador, remitente, revisor, razón, estado y relación de supersesión.

La sucursal y organización deben seguir derivándose y verificándose en servidor. El producto se valida contra el catálogo de la misma sucursal mediante FK compuesta.

### 2.2 Tabla normalizada `branch_product_availability_evidence`

Una fila representa una observación puntual o un intervalo temporal. Columnas propuestas:

- `id` bigint identity primary key.
- `organization_id`, `supermarket_id`, `batch_id`.
- `evidence_kind` constante `product_availability`, vinculada por FK compuesta al lote.
- `product_id` bigint, FK compuesta a `products(supermarket_id,id)`.
- `observation_kind`: `point` o `interval`.
- `availability_status`: `confirmed_stockout`, `possible_stockout` o `confirmed_available`.
- `observed_at` timestamptz para observación puntual.
- `starts_at`, `ends_at` timestamptz para intervalos.
- `source_reference` text no vacío.
- `source_row_number` integer positivo nullable.
- `created_at` timestamptz generado por servidor.

Restricciones:
- Una observación puntual requiere `observed_at` y ambos límites de intervalo NULL.
- Un intervalo requiere `starts_at` y `ends_at`, con `ends_at > starts_at`, y `observed_at` NULL.
- Los timestamps deben incluir zona/offset antes de persistirse como timestamptz; el parser de importación no debe aceptar timestamps naive.
- Los eventos deben estar dentro de la cobertura declarada por el lote, interpretando la cobertura como fechas comerciales de Panamá. El límite final del lote no autoriza eventos fuera de su último día.
- El producto debe pertenecer a la sucursal del lote.
- No se admiten filas duplicadas dentro de un mismo lote por producto, tipo, estado, timestamp/límites y referencia de origen.
- Los intervalos se almacenan con semántica semiabierta `[starts_at, ends_at)`.
- No aplicar una restricción que prohíba toda intersección entre eventos de estados diferentes: los conflictos deben conservarse para que el clasificador falle cerrado y no se pierda evidencia original.

Índice de lectura recomendado: `(organization_id, supermarket_id, product_id, starts_at, ends_at)`, más índice por `(batch_id, product_id)`. Las observaciones puntuales requieren índice por `(batch_id, product_id, observed_at)`.

## 3. Envío atómico

Crear una RPC dedicada `submit_product_availability_evidence_batch` como SECURITY INVOKER, no ampliar de forma ambigua la firma existente de `submit_operational_evidence_batch`.

La nueva RPC debe:
1. Requerir sesión autenticada no Super Admin, acceso a la sucursal y `operational_evidence.submit`.
2. Verificar que la sucursal pertenece a la organización y está activa.
3. Validar categoría de fuente, referencia, nombre de archivo, SHA-256, tamaño máximo, cobertura y versión.
4. Aceptar exclusivamente una lista JSON de eventos de disponibilidad; rechazar arrays vacíos, objetos malformados y campos faltantes.
5. Validar producto, tipo de observación, estado, timestamps con zona, intervalo positivo y límites de cobertura.
6. Insertar lote y filas normalizadas dentro de una sola transacción.
7. Registrar el evento de envío con actor y digest derivados por servidor.
8. Admitir corrección solo mediante `supersedes_batch_id` que apunte a un lote aprobado del mismo tenant, sucursal y tipo de evidencia.
9. No permitir que el payload establezca estado aprobado, remitente, revisor ni timestamps de auditoría.

El lote inicia pendiente. La aprobación continúa usando el evento append-only existente, con revisión por una identidad distinta del remitente y coincidencia exacta del digest.

## 4. RLS, permisos y grants

Reutilizar `operational_evidence.read`, `operational_evidence.submit` y `operational_evidence.review`; no crear permisos paralelos sin una necesidad documentada.

- SELECT de lotes/eventos/filas solo dentro de sucursales autorizadas y con permiso de lectura.
- INSERT de filas normalizadas solo para lotes pendientes de la misma sucursal y organización, con permiso de envío.
- Sin UPDATE o DELETE directo para authenticated sobre filas, lotes o eventos.
- Las funciones SECURITY DEFINER auxiliares deben tener `search_path = ''`, nombres calificados y grants mínimos.
- Las RPC de envío deben permanecer SECURITY INVOKER para respetar RLS.
- No usar service_role en el flujo de clientes.
- No crear políticas que consulten recursivamente `organization_members`; usar helpers ya auditados.
- Probar lecturas, inserciones, FK y sustituciones cruzadas entre tenants.

## 5. Contrato de clasificación

El adapter leerá únicamente eventos de lotes aprobados, no revocados ni supersedidos, bajo cliente autenticado + RLS. Debe verificar:
- coincidencia de organización, sucursal y producto;
- lote y tipo correctos;
- cobertura suficiente para el período;
- digest válido y evento de aprobación con actor, razón y digest coincidentes;
- versión de validador soportada;
- remitente y revisor distintos;
- ausencia de ambigüedad entre versiones aprobadas.

El adapter convertirá las filas de base de datos al contrato de `classify_stockout_evidence` implementado en `src/pri_intelligence/stockout_evidence.py`.

Reglas diarias en `America/Panama`:
- Intervalo aprobado `confirmed_stockout` que intersecta un día de operación/surtido: `confirmed_stockout`; ese día queda censurado para el baseline.
- Observación puntual `confirmed_stockout` o `possible_stockout`: `possible_stockout`; no se inventa duración.
- Intervalo `possible_stockout`: `possible_stockout` para cada día que intersecta.
- `confirmed_available` solo si intervalos aprobados y continuos cubren las 24 horas del día local.
- Huecos, días sin eventos o cobertura incompleta: `unknown`.
- Fechas fuera del surtido aprobado: `not_assorted`.
- Contradicciones conservan prioridad fail-closed; ninguna evidencia de disponibilidad puede neutralizar un quiebre confirmado.
- SHA-256 identifica bytes declarados; no autentica por sí solo al ERP/POS ni al origen de una observación.

## 6. Integración con ventas y pronóstico

No conectar directamente este adapter al motor para habilitar pronósticos en este PR.

La futura composición debe combinar tres contratos independientes:
1. Calendario operativo y surtido aprobados.
2. Evidencia histórica de disponibilidad aprobada.
3. Ventas diarias con procedencia y completitud evaluadas.

Quiebres confirmados/posibles y disponibilidad desconocida deben censurar o bloquear fechas según el contrato de cobertura. Nunca convertir desconocido en disponibilidad confirmada, ventas faltantes en cero, ni quiebres en demanda cero.

La evaluación de pronóstico, el holdout y la aprobación comercial son una cuarta compuerta independiente. Hasta completar todos los controles, cualquier resultado conserva `forecast_eligible = false`.

## 7. Pruebas obligatorias antes de migración

### PostgreSQL 17 + pgTAP
- Lote de disponibilidad válido y filas normalizadas insertadas atómicamente.
- Payload inválido revierte lote y filas sin huérfanos.
- Producto de otra sucursal/tenant rechazado por FK.
- Usuario sin permiso no puede enviar ni leer.
- Owner puede aprobar lote ajeno; remitente no puede autoaprobar.
- Digest distinto, evento de aprobación falso o actor incorrecto rechazados.
- Filas y eventos son append-only.
- Corrección crea nuevo lote y conserva versión previa.
- Lote revocado/supersedido no se consume como evidencia vigente.
- RLS no filtra datos de otro tenant y no presenta recursión.
- Fechas/timestamps en bordes de medianoche Panamá se interpretan correctamente.

### Python
- Cobertura completa, parcial y fuera de período.
- Observaciones puntuales nunca se promueven a intervalos.
- Intervalos contiguos de disponibilidad cubren el día; un hueco no.
- Intervalos semiabiertos y medianoche local.
- Conflicto entre disponibilidad y quiebre.
- Duplicados, timezone naive, IDs cruzados, lotes no aprobados y digests inválidos.
- Paginación, múltiples versiones aprobadas, revocación y RLS denegado.
- El resultado del adapter nunca activa pronósticos.

## 8. Secuencia de implementación

1. Aprobar el diseño de tabla, constraints, RLS y RPC.
2. Añadir migración aditiva y pruebas aisladas PostgreSQL 17/pgTAP.
3. Implementar validador CSV/JSON y envío atómico.
4. Implementar adapter autenticado de disponibilidad con paginación y fail-closed.
5. Integrar adapter con calendario/surtido y ventas en una composición diagnóstica, sin pronóstico.
6. Ejecutar pruebas de aislamiento, casos temporales y evaluación con datos sintéticos.
7. Solo después de un piloto autorizado, revisar fuentes reales y backtesting.

## 9. Límites explícitos

Este contrato no ejecuta migraciones, no accede a Supabase Principal, no usa datos de clientes, no crea un entorno staging, no despliega, no autentica externamente el ERP/POS, no estima ventas perdidas y no habilita pronósticos.
