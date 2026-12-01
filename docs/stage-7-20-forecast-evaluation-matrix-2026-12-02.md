# PRI Intelligence — matriz de evaluación de pronósticos (etapa 7.20)

**Estado:** experimental; evaluación sintética offline  
**Fecha:** 2026-12-02  
**Alcance:** documentar qué comportamientos cubren las pruebas actuales y qué evidencia falta antes de considerar un modelo para uso operativo.

## 1. Qué se está evaluando

El motor actual compara cuatro baselines deterministas:

- `seasonal_naive_7`: repite el patrón de los últimos siete días.
- `moving_average_7`: proyecta el promedio de los últimos siete días.
- `naive_last`: mantiene el último valor observado.
- `linear_trend_28`: extrapola una tendencia lineal ajustada sobre hasta 28 días.

La selección se realiza mediante MAE en ventanas rolling-origin anteriores al holdout. Los últimos siete días quedan reservados para una evaluación final independiente. MAE, WAPE y sesgo firmado se calculan sobre las mismas observaciones. WAPE y sesgo porcentual quedan indefinidos cuando la demanda real total es cero.

## 2. Matriz de escenarios sintéticos cubiertos

| Escenario | Construcción de prueba | Comportamiento comprobado |
|---|---|---|
| Demanda semanal | Patrón fijo de siete días | El baseline estacional puede recuperar el ciclo semanal |
| Crecimiento gradual | Incremento lineal diario | La tendencia lineal supera a baselines simples en MAE para el fixture |
| Demanda intermitente | Unidades positivas espaciadas entre ceros | Se mide la serie diaria explícita; no se rellenan fechas ausentes |
| Demanda cero | Todos los días con cero unidades observadas | MAE cero y WAPE indefinido |
| Cambio de nivel | Nivel bajo seguido por nivel alto | La proyección futura puede reflejar el nivel reciente |
| Tendencia decreciente | Descenso gradual hasta cero | El pronóstico no devuelve unidades negativas |
| Estacionalidad más tendencia | Ciclo semanal con crecimiento | Todos los modelos se evalúan con folds completos |
| Horizonte extendido | Pronóstico de 14 días | Se mantiene el patrón semanal del baseline estacional |

Estos fixtures prueban propiedades deterministas del código; no son mediciones de precisión sobre supermercados reales.

## 3. Métricas e interpretación

- **MAE:** error absoluto medio en unidades por día. Se usa actualmente para seleccionar el baseline.
- **WAPE:** error absoluto total dividido entre unidades reales totales. No se define si el total real es cero.
- **Sesgo en unidades/día:** promedio de pronóstico menos real. Positivo indica sobrepronóstico; negativo, subpronóstico.
- **Sesgo porcentual:** suma de errores firmados dividida entre unidades reales totales. No se define si el total real es cero.

MAE y sesgo no son intercambiables: errores positivos y negativos pueden cancelarse en el sesgo aunque el MAE siga siendo alto. Por eso las métricas se conservan juntas.

## 4. Controles temporales y de integridad

La evaluación actual requiere:

- una sola sucursal y un solo producto por serie;
- fechas diarias consecutivas, únicas y ordenadas antes del cálculo;
- valores de unidades finitos y no negativos;
- al menos 42 días para disponer de selección temporal y holdout;
- al menos tres folds completos de siete días en selección;
- holdout final de siete días que no participa en la elección del modelo.

Los días faltantes se rechazan. No se interpretan como cero ventas, porque una ausencia de registro no demuestra demanda cero ni disponibilidad física.

## 5. Lo que esta matriz NO demuestra

La evaluación sintética no acredita:

- precisión comercial en supermercados panameños;
- autenticidad o integridad de datos POS/ERP;
- disponibilidad física histórica del producto;
- robustez ante promociones, feriados, cambios de precio, devoluciones o quiebres;
- calibración de intervalos de predicción;
- rendimiento por categoría, sucursal, región o temporada;
- beneficio económico, reducción de merma o mejora de reposición.

Tampoco autoriza que PRI recomiende compras o ejecute reposición automática.

## 6. Evidencia necesaria para avanzar

Antes de evaluar modelos con datos reales se requiere, como mínimo:

1. Una fuente POS/ERP identificada y autorizada por el supermercado.
2. Evidencia verificable de origen, integridad, alcance y período del extracto.
3. Cobertura diaria de ventas reconciliada y evidencia independiente de surtido/disponibilidad.
4. Separación explícita de días con cero ventas, días no surtidos y días con quiebre confirmado.
5. Backtesting temporal por producto/sucursal, con holdout sin fuga de información.
6. Comparación contra baseline y métricas segmentadas; revisión de sesgo y estabilidad.
7. Criterios de aceptación aprobados antes de observar los resultados finales.

La autenticidad de la fuente, la cobertura histórica, la evaluación del modelo y la aprobación operativa son puertas independientes. Ningún hash, fixture sintético, resultado de CI ni aprobación documental sustituye esas evidencias.

## 7. Decisión de etapa

**Resultado:** la base experimental tiene cobertura de pruebas para patrones sintéticos variados y métricas de error con sesgo firmado.  
**Decisión:** mantener todos los modelos en estado experimental. No habilitar elegibilidad operativa, recomendaciones de reposición ni ejecución de pronósticos para clientes hasta completar las puertas de evidencia y aprobación descritas arriba.
