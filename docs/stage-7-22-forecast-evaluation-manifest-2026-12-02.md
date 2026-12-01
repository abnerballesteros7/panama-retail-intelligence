# PRI Intelligence — manifiesto reproducible de evaluación (etapa 7.22)

**Estado:** implementado en prototipo experimental; pendiente de CI y revisión  
**Fecha:** 2026-12-02  
**Alcance:** identificar la configuración determinista completa utilizada para evaluar y generar un pronóstico baseline.

## 1. Contrato del manifiesto

Cada resultado de `forecast_product_demand` incluye:

- `evaluation_manifest`: descripción legible de la ejecución;
- `evaluation_fingerprint`: digest SHA-256 de ese manifiesto;
- `dataset_fingerprint`: digest independiente de la serie normalizada de entrada.

El manifiesto registra el identificador y versión del motor, huella del dataset, horizonte solicitado, orden de modelos, métrica de selección, método temporal, mínimos de entrenamiento, horizonte de folds, cantidad mínima de folds, duración del holdout y ventana de tendencia.

La versión del motor y el esquema del manifiesto son contratos explícitos. Si cambia el algoritmo, sus parámetros o la metodología, debe actualizarse la versión correspondiente antes de considerar comparables las ejecuciones.

## 2. Separación de huellas

- **Dataset fingerprint:** responde qué serie normalizada fue evaluada; no incluye configuración del modelo.
- **Evaluation fingerprint:** responde qué contrato/configuración determinista se aplicó a esa serie.

Por eso, el mismo dataset con horizontes de 7 y 14 días conserva la huella del dataset, pero produce huellas de evaluación distintas.

## 3. Propiedades verificadas

- Ejecuciones idénticas producen el mismo manifiesto y la misma huella de evaluación.
- Cambiar el horizonte cambia la huella de evaluación sin alterar la huella del dataset.
- El manifiesto expone motor, versión, modelos, métrica de selección y parámetros temporales.
- La huella usa JSON UTF-8 canónico, claves ordenadas y separadores compactos.

## 4. Límites

La huella no almacena el dataset ni el código fuente, no garantiza que el entorno de ejecución sea idéntico, no autentica el origen POS/ERP y no prueba la veracidad o completitud de los datos. La reproducción exacta requiere conservar por separado el dataset autorizado, el código/commit y el entorno de dependencias correspondiente. No se declara reproducibilidad bit a bit entre entornos arbitrarios.

La autenticidad del origen, cobertura histórica, disponibilidad física, evaluación del modelo y aprobación operativa siguen siendo puertas independientes. El dataset permanece clasificado como `caller_supplied_not_verified`.

## 5. Alcance

Cambio limitado al motor experimental Python, sus pruebas y esta documentación. No introduce persistencia, tablas, migraciones, almacenamiento de artefactos, secretos, conectores, llamadas de red, acceso a Supabase, activación de pronósticos ni recomendaciones de compra/reposición. No modifica datos ni configuración de producción.
