# PRI Intelligence — huella de resultado de pronóstico (etapa 7.23)

**Fecha:** 2 de diciembre de 2026  
**Estado:** implementación experimental pendiente de CI.  
**Alcance:** añadir una identidad criptográfica determinista al resultado completo de una evaluación baseline.

## 1. Tres identidades independientes

Cada resultado experimental dispone ahora de tres huellas:

1. `dataset_fingerprint`: identifica la serie diaria normalizada de entrada.
2. `evaluation_fingerprint`: identifica el manifiesto de configuración y metodología.
3. `result_fingerprint`: identifica la salida determinista de esa ejecución.

La huella del resultado cubre el esquema de salida, las huellas de dataset y evaluación, período histórico, horizonte, modelo seleccionado, métricas de backtesting y valores pronosticados.

## 2. Canonicalización

El payload se serializa como JSON UTF-8 con claves ordenadas, separadores compactos y `allow_nan=False`; el digest es SHA-256. La canonicalización se versiona como `pri_forecast_result_v1`.

La propia huella no se incluye en el payload, evitando autorreferencia. Campos explicativos no deterministas o limitaciones textuales quedan fuera del digest; la identidad se centra en datos, configuración, métricas y predicciones.

## 3. Propiedades probadas

- Ejecuciones idénticas producen la misma huella de resultado.
- Un cambio en la serie de entrada produce una huella distinta.
- El payload incluye las métricas, el modelo elegido y la salida del pronóstico.
- La huella de resultado no sustituye ni modifica las huellas de dataset y configuración.

## 4. Límites

SHA-256 identifica contenido; no autentica el POS/ERP, no prueba veracidad/completitud de datos, no certifica precisión del modelo y no sustituye una firma de artefacto. Tampoco conserva por sí solo el resultado ni permite reconstruirlo sin dataset, código y entorno originales.

El resultado sigue siendo `experimental_baseline` y los datos `caller_supplied_not_verified`. No habilita elegibilidad comercial ni recomendaciones operativas.

## 5. Alcance de implementación

Solo módulo Python experimental, pruebas y documentación. No añade persistencia, Supabase, migraciones, conectores, secretos, almacenamiento ni cambios de dashboard. No ejecuta pronósticos en producción ni modifica datos de clientes.
