# Stage 7.2 — Protocolo de evaluación de PRI Intelligence

**Fecha:** 1 de diciembre de 2026  
**Estado:** protocolo de ingeniería propuesto; no equivale a validación comercial ni autoriza despliegue.  
**Alcance:** evaluación offline, reproducible y tenant-safe del motor de predicción de demanda.

## 1. Objetivo

Definir cómo comparar modelos de pronóstico para una serie diaria de producto/sucursal sin confundir resultados sintéticos con precisión real. El objetivo inmediato es seleccionar candidatos para experimentación; no activar recomendaciones operativas ni automatizar compras.

## 2. Principios no negociables

1. La unidad de evaluación es una serie de un producto en una sucursal, con identidad y autorización resueltas fuera del modelo.
2. Una ausencia de fila no equivale a cero ventas. Solo se incorporan ceros cuando el calendario y la disponibilidad estén confirmados.
3. Una evaluación usa una única fuente de ventas previamente definida. No se mezclan `daily_sales` y tickets POS sin conciliación demostrada.
4. Los datos se ordenan cronológicamente. Nunca se permite que observaciones futuras entren en features, selección, normalización o ajuste.
5. La selección del modelo y la medición final se hacen en períodos distintos.
6. Los resultados se reportan por serie y por segmentos; un promedio global no debe ocultar productos o sucursales con mal desempeño.
7. El modelo no recibe ni decide `organization_id`, `branch_id` o permisos. Esos límites los impone el backend.
8. Los datos de una organización no se usan para entrenar un modelo global sin autorización explícita, documentada y revocable para usos futuros.

## 3. Fases de evaluación

### Fase A — Validación del contrato de datos

Antes de entrenar, verificar:
- identidad de sucursal y producto autorizada;
- fecha comercial local, zona horaria y calendario;
- unidad de medida y consistencia de SKU;
- duplicados, nulos, valores negativos/no finitos y correcciones;
- cobertura temporal y días faltantes;
- días confirmados con cero ventas, días cerrados y disponibilidad desconocida;
- cambios de catálogo, altas/bajas y sustituciones de producto;
- promociones, precios, devoluciones y quiebres de stock, si existen;
- fuente única y trazabilidad del lote de origen.

Una serie que no supere estas validaciones se excluye con motivo explícito; no se rellena silenciosamente.

### Fase B — Baselines

Comparar siempre contra modelos simples:
- último valor observado;
- promedio móvil de siete días;
- patrón estacional de siete días;
- tendencia lineal reciente.

Los baselines son referencia mínima. Un modelo más complejo no se acepta solo por ser ML o Deep Learning.

### Fase C — Validación temporal

- Mantener orden cronológico estricto.
- Usar rolling-origin backtesting para selección y ajuste de hiperparámetros.
- Reservar un holdout final no utilizado para elegir modelos.
- Evaluar horizontes de 7 y 14 días por separado.
- Repetir con múltiples ventanas temporales cuando la longitud histórica lo permita.
- Guardar los límites temporales de cada fold y el identificador/versionado del dataset.
- No usar particiones aleatorias para series temporales.

El prototipo actual exige al menos 42 días consecutivos y reserva los últimos siete días para un holdout inicial. Este mínimo permite una primera prueba técnica, pero no garantiza cobertura estacional suficiente ni robustez comercial. Para evaluación comercial se necesitarán ventanas y períodos más representativos.

### Fase D — Métricas

Reportar como mínimo:
- **MAE:** error absoluto medio en unidades; facilita interpretación operativa.
- **WAPE:** error absoluto total dividido por ventas reales totales; reportar como no disponible cuando el denominador sea cero.
- **Sesgo (bias):** error firmado agregado para detectar sobrepronóstico o subpronóstico sistemático.
- **Cobertura:** cantidad y proporción de series/días evaluables frente a los elegibles.
- **Distribución por segmento:** resultados por sucursal, categoría, volumen, intermitencia y horizonte, cuando esas etiquetas sean confiables.

No presentar una sola cifra sin número de series, fechas, horizonte, fuente y cobertura. No comparar métricas calculadas sobre poblaciones distintas como si fueran equivalentes.

### Fase E — Criterio para avanzar

Un candidato solo puede avanzar a una prueba controlada si:
1. supera controles de calidad y aislamiento;
2. mejora de forma consistente frente a baselines pertinentes en el holdout;
3. no empeora de forma material segmentos críticos;
4. su sesgo y variabilidad son aceptables para el caso de uso, con umbrales definidos antes de mirar el resultado;
5. puede reproducirse desde dataset y código versionados;
6. se documentan límites, incertidumbre y escenarios donde no debe usarse.

Los umbrales numéricos de aceptación quedan deliberadamente sin fijar hasta conocer el comportamiento de los datos y el costo comercial de cada tipo de error. No se deben inventar porcentajes de precisión.

## 4. Secuencia de modelos

1. Baselines deterministas.
2. ML tabular o regresión regularizada cuando existan suficientes series y variables fiables (calendario, precio, promociones, categoría y disponibilidad).
3. Modelos de series temporales más complejos solo si los baselines y ML muestran límites claros y el volumen de datos lo justifica.
4. Deep Learning (por ejemplo, N-BEATS/N-HiTS o arquitecturas temporales equivalentes) únicamente si el número de series, longitud histórica, costo de entrenamiento y backtesting justifican su complejidad.

No se entrenará un modelo global con datos de clientes sin consentimiento explícito. La especialización local usa exclusivamente datos de la organización/sucursal correspondiente. La composición global + local debe evaluarse contra cada componente por separado para demostrar que realmente aporta valor.

## 5. Gobernanza del aprendizaje híbrido

- Dataset global: solo fuentes sintéticas, públicas o datos con autorización documentada para ese propósito.
- Dataset local: limitado a la organización que lo originó.
- Versionar propósito, procedencia, período, transformaciones, exclusiones y autorización aplicable.
- No exponer a una organización ejemplos, métricas detalladas, parámetros ni artefactos de otra.
- La revocación detiene usos futuros y activa el proceso de gobernanza definido; no prometer borrado instantáneo de influencia de un modelo ya entrenado.
- No entrenar Gemini/LLM con ventas de clientes como parte de este motor predictivo.
- No activar federated learning ni differential privacy como si estuvieran implementados; son líneas de investigación futuras.

## 6. Salida de una evaluación reproducible

Cada ejecución debe producir un informe con:
- ID y versión del dataset;
- fuente y reglas de preparación;
- sucursal/producto o segmentos autorizados, sin exponer identidades a otros tenants;
- período de entrenamiento, folds y holdout;
- horizonte y frecuencia;
- modelos comparados y configuración;
- MAE, WAPE, sesgo y cobertura;
- resultados por segmento;
- exclusiones y limitaciones;
- versión de código y entorno;
- decisión: descartar, continuar experimento o solicitar revisión para piloto.

Los artefactos de evaluación deben almacenarse con aislamiento por tenant y controles de acceso equivalentes a los datos de origen.

## 7. Límites del estado actual

A la fecha de este protocolo:
- existe un prototipo puro de Python con cuatro baselines;
- las pruebas sintéticas cubren tendencia, demanda intermitente, ceros confirmados, cambio de nivel y patrón semanal;
- el CI del HEAD `ad0f5b1547beccd3600fff84ba7d7e03b2e23580` pasó Python, build de producción y PostgreSQL/pgTAP;
- no hay evaluación con datos reales autorizados;
- no hay entrenamiento ML/DL, registro de modelos, pipeline de consentimiento, integración con PRI AI, persistencia de pronósticos ni despliegue productivo.

Por tanto, no se anuncian porcentajes de precisión, ahorro, reducción de merma ni retorno de inversión.

## 8. Próximas acciones

1. Mantener el motor determinista y ampliar pruebas sintéticas para edge cases y estabilidad.
2. Revisar que los escenarios sintéticos no se conviertan en criterios de precisión comercial.
3. Preparar, sin conectarse a Supabase Principal, un procedimiento de auditoría agregada para un futuro entorno aislado autorizado.
4. Cuando exista staging, medir cobertura y calidad antes de entrenar ML.
5. Solo entonces decidir si ML, Deep Learning o una calibración local/global aporta mejora demostrable.

La aceptación real de Supabase aislado pendiente de Stage 6 continúa siendo una condición separada antes de producción comercial.
