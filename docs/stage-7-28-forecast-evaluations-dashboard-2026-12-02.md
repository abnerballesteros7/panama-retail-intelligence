# Stage 7.28 — historial de evaluaciones en el workspace

**Estado:** integración de interfaz fusionada mediante PR #107 el 2026-12-02 (commit `14279ff4081e747f3602c930db47190b042a9a99`). CI de PR #547 y ejecución posterior a la fusión #548 terminaron con `success`; la suite validó 469 pruebas Python + 46 subpruebas, construcción de imagen de producción, PostgreSQL 17 y pgTAP. La aceptación visual/manual con usuarios reales y la confirmación del despliegue Streamlit siguen pendientes.

## Objetivo

Conectar los artefactos de evaluación persistidos en Stage 7.25–7.27 con el workspace Streamlit, manteniendo aislamiento por sucursal y lectura estricta. Esta etapa no crea evaluaciones ni ejecuta pronósticos.

## Implementación

- Se añade la página **Inteligencia** a la navegación del workspace únicamente cuando el principal autenticado tiene `intelligence.evaluations.read` en al menos una sucursal del alcance seleccionado.
- La página excluye explícitamente a Super Admin del historial de datos de clientes, respetando la política del Capability Registry.
- Si el alcance contiene varias sucursales, la página permite seleccionar únicamente sucursales activas con el permiso exacto.
- La lectura delega en `read_forecast_evaluation_artifacts`, la misma capacidad reautenticada usada por PRI AI Core. No duplica consultas SQL ni elude el Security Engine.
- Se muestran hasta 50 artefactos recientes con producto, modelo, horizonte, MAE, WAPE, sesgo, número de observaciones, estado de procedencia y fecha.
- El detalle presenta huellas y metadatos de ejecución. Se advierte que una huella o un identificador declarado no autentica el origen POS/ERP ni certifica precisión comercial.
- Se habilita exportación CSV del historial visible.
- La página no ofrece botones de generación, edición ni eliminación. No llama a la RPC de escritura ni utiliza `service_role`.

## Autorización y aislamiento

1. La navegación se construye con permisos de las sucursales seleccionadas.
2. El renderer vuelve a filtrar sucursales activas con `intelligence.evaluations.read`.
3. Antes de consultar, la función de página valida el permiso exacto de la sucursal seleccionada.
4. La lectura se delega al Capability Registry, que vuelve a resolver identidad y permisos.
5. PostgreSQL aplica RLS en `public.intelligence_evaluation_artifacts`.
6. La respuesta y la tabla de presentación descartan cualquier fila cuyo `supermarket_id` no coincida con la sucursal solicitada.

Los usuarios Employee no reciben la página por defecto. Super Admin tampoco recibe esta vista de datos de clientes.

## Pruebas

- Navegación: permiso de lectura habilita Inteligencia; ausencia de permiso y sucursales distintas no filtran la página.
- Renderer/helpers: sucursales inactivas, Super Admin, permiso faltante, IDs booleanos y límites inválidos son rechazados.
- Lectura: se delega en la capacidad registrada con el branch exacto y límite definido.
- Presentación: filas de otra sucursal se excluyen y métricas malformadas no rompen la vista.

## Estado de datos alojados al 2026-12-02

Una consulta de solo lectura al proyecto Supabase confirmó:

| Tabla | Filas |
|---|---:|
| `intelligence_evaluation_artifacts` | 0 |
| `daily_sales` | 0 |
| `daily_sales_import_observations` | 0 |
| `csv_imports` de tipo `daily_sales` | 0 |
| `operational_evidence_batches` | 0 |
| `branch_operating_calendar_evidence` | 0 |
| `branch_product_assortment_evidence` | 0 |
| `branch_product_availability_evidence` | 0 |
| `inventory_movements` | 0 |

Por tanto, la vista se desplegará con un estado vacío honesto: no existen evaluaciones ni evidencias de producción con las que crear una evaluación real. No se insertaron datos sintéticos ni se alteraron datos de producción para forzar un resultado.

## Límites y siguientes gates

- La página muestra el historial cuando existan artefactos; no integra todavía un flujo de ingestión POS/ERP real.
- El pipeline Stage 7.27 solo persiste si recibe una serie y contrato elegibles. Los adaptadores de cobertura actuales bloquean el pronóstico cuando faltan completitud de origen o evidencia histórica de stockout.
- Los lotes de calendario/surtido y las observaciones de ventas necesitan datos reales, aprobaciones independientes y procedencia validable.
- El contrato de evidencia operativa aprobado y el contrato de pipeline deben converger sin debilitar sus validaciones. No se debe cambiar la clasificación de evidencia para hacer pasar artificialmente un contrato.
- La autenticidad de un archivo CSV no equivale a autenticidad del sistema POS/ERP que lo generó.
- No se habilitarán compras, reposición ni decisiones comerciales automáticas hasta superar evaluación temporal, backtesting independiente y aceptación operativa.

## Resultado y criterios de cierre

Los criterios de integración de código quedaron satisfechos con PR #107 y CI #547:

1. CI Python, PostgreSQL y pgTAP verde (469 pruebas Python + 46 subpruebas).
2. Navegación limitada al permiso exacto.
3. Consulta delegada al Capability Registry y RLS.
4. Sin rutas de escritura desde el dashboard.
5. Estado vacío correcto cuando no hay artefactos.
6. README y documentación distinguen UI implementada, datos alojados disponibles y validación comercial real.

**No se declara terminada la aceptación operativa:** falta recorrer la pantalla en Streamlit con sesiones reales Owner, Manager y Analyst, confirmar el despliegue de Streamlit Cloud y cargar evidencia POS/ERP real. La consulta alojada continúa mostrando cero datos y la vista vacía es el comportamiento correcto.
