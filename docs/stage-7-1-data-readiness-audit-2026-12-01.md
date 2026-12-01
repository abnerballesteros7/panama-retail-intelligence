# Stage 7.1 — Auditoría de preparación de datos para PRI Intelligence

**Fecha:** 1 de diciembre de 2026  
**Repositorio:** `abnerballesteros7/panama-retail-intelligence`  
**Alcance:** revisión estática del código y del snapshot PostgreSQL versionado en `tests/database/schema.sql`.  
**Estado:** diagnóstico preliminar completado; auditoría de datos reales pendiente.

> Este informe no afirma que se hayan consultado datos actuales de clientes. No se conectó a Supabase Principal ni se ejecutaron consultas, pruebas, fixtures o migraciones contra producción. El snapshot es evidencia estructural de CI, no un censo de datos vivos.

## 1. Conclusión ejecutiva

PRI ya tiene componentes de datos que pueden servir como base para pronósticos por producto y sucursal, pero **todavía no hay evidencia suficiente para declarar viable un pronóstico comercial con datos reales**.

La fuente candidata más directa es `daily_sales`, porque registra fecha, sucursal, producto, unidades e importe en granularidad diaria. Sin embargo:
- El cierre de PRI AI v1 documentó que, en la comprobación realizada el 30-NOV-2026, las tablas `daily_sales`, `sales` y `sale_items` estaban vacías en el entorno consultado.
- No se ha confirmado si desde entonces se cargaron datos válidos.
- No se ha medido cobertura histórica, continuidad, proporción de ceros, duplicados operativos, devoluciones, promociones ni quiebres de stock.
- PRI tiene dos rutas de datos comerciales: ventas diarias agregadas y tickets POS. No deben sumarse entre sí porque pueden representar los mismos hechos comerciales.

**Decisión:** continuar con preparación y pruebas analíticas usando fixtures sintéticos reproducibles; no seleccionar ni prometer un modelo productivo hasta medir un conjunto histórico real autorizado en un entorno aislado.

## 2. Fuentes y estructura verificadas

### 2.1 `daily_sales` — fuente candidata para demanda diaria

Columnas relevantes:
- `supermarket_id`: sucursal.
- `product_id`: producto.
- `sale_date`: fecha comercial de tipo `date`, sin hora ni zona horaria.
- `quantity_sold`: unidades vendidas, numeric(14,3), no negativo.
- `total_amount`: importe, numeric(14,2), no negativo.
- `source`: origen, por defecto `csv`.

Integridad observada en el snapshot:
- Unicidad por `(supermarket_id, product_id, sale_date)`.
- FK compuesta que exige que el producto pertenezca a la misma sucursal.
- Checks que impiden cantidades e importes negativos.
- Índices por sucursal/fecha y por producto.

La granularidad es apropiada para una serie diaria producto-sucursal, siempre que el proceso de carga mantenga semántica consistente y los días sin fila se distingan de días con cero ventas.

### 2.2 `sales` y `sale_items` — tickets POS

`sales` registra encabezados de tickets con sucursal, identificador externo, `sold_at` (timestamp with time zone), total no negativo y origen.

`sale_items` registra producto, cantidad positiva, precio unitario no negativo, descuento no negativo y sucursal. El snapshot incluye relaciones compuestas para mantener la correspondencia entre ticket, producto y sucursal.

La importación de tickets usa `pri_import_sale_with_items` y contempla idempotencia por identificador externo dentro de la sucursal. Los reportes convierten `sold_at` a `America/Panama` para obtener la fecha comercial.

**Riesgo de doble conteo:** `daily_sales` y POS pueden ser dos representaciones del mismo período. Los reportes actuales presentan ambas fuentes por separado. Antes de entrenar debe elegirse una sola fuente de verdad o definirse una conciliación formal; nunca concatenarlas o sumarlas sin deduplicación demostrada.

### 2.3 `inventory` y `inventory_movements`

`inventory` guarda existencia actual y stock mínimo por sucursal/producto, con unicidad por `(supermarket_id, product_id)` y restricciones no negativas.

`inventory_movements` es un ledger append-only documentado para entradas, salidas, ajustes y saldos iniciales. Registra delta, stock anterior/posterior, motivo, usuario y fecha de creación. Puede ayudar a reconstruir cambios de inventario desde que el ledger está completo, pero no demuestra por sí solo demanda perdida ni garantiza una historia anterior a su adopción.

La importación CSV de inventario hace upsert de la existencia actual; una instantánea actual no equivale a una serie histórica de stock.

### 2.4 `products`

Incluye SKU, código de barras, nombre, marca, categoría, unidad y estado activo. El SKU es único por sucursal y la relación de producto está vinculada a su sucursal.

La categoría y unidad podrían aportar segmentación; deben validarse sus valores, consistencia y cobertura antes de usarlas como variables.

### 2.5 `price_history`

Existe una tabla y una importación de historial de precios. Su cobertura temporal, frecuencia y consistencia no se han medido. Puede ser relevante para interpretar cambios de demanda por precio, pero no se debe incorporar al modelo hasta auditarla.

## 3. Flujos de carga existentes

Revisión estática de `src/imports.py`:
- `daily_sales`: requiere SKU, fecha, cantidad e importe; valida fecha y valores no negativos; la descripción indica una fila por producto/día y que no sobrescribe registros existentes. La escritura es INSERT, no upsert.
- `inventory`: requiere SKU y stock; mínimo es opcional; la escritura es upsert por sucursal/producto.
- `individual_sales`: requiere identificador externo, fecha/hora, SKU, cantidad y precio unitario; se agrupa por ticket y se envía por RPC transaccional.
- La validación de duplicados de CSV es interna al archivo; la restricción de unicidad de `daily_sales` protege también la base.

Implicación: las recargas de `daily_sales` no deben tratarse como actualización silenciosa de un día existente. Se necesita una política explícita de corrección/reconciliación de datos antes de generar series confiables.

## 4. Integración actual con PRI AI y reportes

- La herramienta `get_sales_summary` consulta solo `daily_sales`; no consulta `sales` ni `sale_items`.
- La herramienta devuelve agregados diarios de sucursal (unidades e importe), con permiso `sales.read`, sucursal activa, autorización por Security Engine/RLS, máximo 366 días y límite de 5.000 filas.
- Esa herramienta no devuelve desgloses por producto; por tanto, no puede por sí sola servir el pronóstico producto-sucursal propuesto.
- `src/reports.py` ya contiene agregación por producto y sucursal para `daily_sales`, y un camino separado para tickets POS.
- La capa predictiva debe ser un módulo determinista separado del LLM. PRI AI debe consumir resultados tipados, no inventar pronósticos ni ejecutar consultas arbitrarias.

## 5. Brechas para pronosticar demanda de forma fiable

| Brecha | Por qué importa | Estado |
|---|---|---|
| Datos reales positivos y actuales | Sin observaciones no se mide precisión | No verificado desde 30-NOV |
| Cobertura histórica por SKU/sucursal | Define si hay historia suficiente | Pendiente |
| Días faltantes vs. cero ventas | No son equivalentes | Pendiente |
| Productos nuevos/descontinuados | Cambian la longitud y validez de la serie | Pendiente |
| Devoluciones/anulaciones | Los checks actuales no permiten cantidades/importes negativos en estas tablas | No hay flujo validado en este corte |
| Promociones y cambios de precio | Pueden explicar cambios de demanda | Fuente/cobertura pendiente |
| Quiebres de stock | Ventas observadas pueden subestimar demanda | No hay serie histórica validada |
| Calendario y estacionalidad | Feriados, quincenas y eventos afectan patrones | Variables aún no definidas |
| Conciliación daily_sales vs POS | Evita duplicar ventas | Pendiente |
| Correcciones/reimportaciones | INSERT diario no reemplaza registros existentes | Política pendiente |

No se debe interpretar una ausencia de fila como cero ventas sin una regla de negocio y evidencia de que el producto estuvo disponible para la venta.

## 6. Contrato de datos propuesto para la primera evaluación

Para cada combinación sucursal/producto/día:
- `branch_id` (derivado de `supermarket_id` autorizado).
- `product_id`.
- `sale_date` (fecha comercial de Panamá definida por el sistema de origen).
- `units_sold` (cantidad diaria no negativa).
- `revenue` (importe diario no negativo, solo para diagnóstico/variables posteriores).
- `source_system` y `source_batch_id` para trazabilidad, si pueden obtenerse sin alterar el significado del dato.
- Indicador de calidad/disponibilidad solo si existe evidencia de stock o calendario operativo.

El conjunto de evaluación debe contener un calendario diario explícito para distinguir:
1. día con venta positiva;
2. día confirmado abierto/disponible sin ventas;
3. día cerrado/no operativo;
4. día sin datos o disponibilidad desconocida.

No convertir automáticamente los casos 3 y 4 en cero.

## 7. Plan de validación cuando exista un entorno aislado con datos autorizados

1. Confirmar entorno aislado y autorización del propietario de los datos. No usar Supabase Principal.
2. Obtener conteos agregados, sin PII: filas por fuente, rango min/max, sucursales, productos, días, duplicados, nulos y valores fuera de rango.
3. Medir días cubiertos y huecos por producto/sucursal; distinguir cero explícito de ausencia.
4. Revisar muestras controladas y conciliar totales de daily_sales contra POS para un período acotado, sin mezclar ambas fuentes.
5. Revisar política de corrección de ventas, devoluciones, cierres de caja y zona horaria.
6. Construir un conjunto de evaluación temporal; separar por fecha y evitar fuga de información.
7. Comparar baselines (naive, último período comparable y promedio móvil/semanal) antes de modelos más complejos.
8. Reportar MAE y WAPE junto con cobertura y número de series evaluables; definir el tratamiento de denominador cero.
9. Repetir la prueba de aislamiento por organización/sucursal y rol usando identidades de staging.

## 8. Prototipo inicial de Stage 7.2

Se añadió `src/pri_intelligence/forecasting.py`, un motor experimental puro de Python con cuatro baselines transparentes:
- `naive_last`: repite la última observación.
- `moving_average_7`: repite el promedio de los últimos siete días.
- `seasonal_naive_7`: repite el patrón de los últimos siete días.
- `linear_trend_28`: ajusta una tendencia lineal por mínimos cuadrados sobre hasta los últimos 28 días y extrapola sin permitir unidades negativas.

La selección del modelo se realiza únicamente con folds rolling-origin anteriores al período final reservado. Los últimos siete días quedan fuera de la selección y se usan como holdout temporal independiente para comparar todos los candidatos una vez. El pronóstico futuro se genera después reajustando el modelo seleccionado con toda la historia disponible. Se reportan MAE y WAPE; si el total real del período es cero, WAPE devuelve `null`. La separación reduce el sesgo de evaluar el mismo período que se usó para elegir el ganador, aunque un único holdout de siete días sigue siendo una evaluación limitada.

Controles del prototipo:
- Exige una sola sucursal y un solo producto por serie.
- Exige al menos 42 días consecutivos explícitos: 14 días mínimos de entrenamiento, al menos tres folds de selección rolling-origin y siete días finales reservados para holdout.
- Rechaza fechas duplicadas, días faltantes, IDs inválidos y unidades negativas/no finitas.
- Solo acepta horizontes de 7 o 14 días.
- No consulta base de datos, no llama a proveedores LLM, no escribe datos y no está integrado con PRI AI.
- Las pruebas usan series sintéticas deterministas para tendencia creciente/decreciente, demanda intermitente, ceros confirmados, cambio de nivel y estacionalidad con tendencia; no constituyen evidencia de precisión comercial.

Se añadieron pruebas en `tests/test_pri_intelligence_forecasting.py` y `tests/test_pri_intelligence_synthetic_experiments.py`. Después se endureció la evaluación para separar selección y holdout, se elevó la historia mínima a 42 días y se añadieron pruebas específicas de esa separación. La ejecución CI `46591365936`, sobre el HEAD `ad0f5b1547beccd3600fff84ba7d7e03b2e23580`, terminó correctamente: suite Python, construcción de la imagen de producción, construcción e inicialización de PostgreSQL 17, diagnóstico del esquema, pruebas pgTAP y limpieza del contenedor. Esto valida la ejecución automatizada en CI; no demuestra precisión comercial ni sustituye la evaluación con datos reales autorizados.

No se recomienda crear migraciones ni tablas de persistencia de pronósticos todavía. Primero deben conocerse frecuencia de cálculo, volumen, retención, claves tenant-safe y políticas RLS necesarias.

## 9. Resultado y siguiente paso

**Resultado 7.1 (revisión estática):** fuentes y estructura candidatas identificadas; riesgos de doble conteo y calidad documentados; no se puede declarar todavía que existan datos reales suficientes.

**Prototipo 7.2:** motor baseline experimental con cuatro candidatos, backtesting para selección y holdout final separado. La revisión CI del HEAD actual terminó correctamente en la ejecución `46591365936`.

**Siguiente paso:** formalizar el protocolo de evaluación comparativa y ampliar experimentos sintéticos controlados. Los modelos ML adicionales solo se considerarán después de medir cobertura y calidad de datos reales en un entorno Supabase aislado autorizado. No se conectará Supabase Principal.

La aceptación real de Supabase aislado pendiente de Stage 6 sigue siendo un requisito separado antes de producción comercial.
