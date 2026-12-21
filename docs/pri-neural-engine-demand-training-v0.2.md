# PRI Neural Engine — entrenamiento offline de demanda v0.2

**Estado:** experimento offline; no habilitado como pronóstico comercial ni como tarea automática.

## Qué incorpora

`src.pri_neural_engine.demand_training.run_demand_model_experiment` entrena un MLP pequeño de CPU con una serie diaria de un producto y una sucursal. Compara el candidato neuronal con `seasonal_naive_7`.

La separación cronológica es:
- 70% inicial para entrenar el candidato y generar el primer modelo de validación.
- 15% siguiente para seleccionar entre MLP y baseline.
- 15% final reservado para evaluación independiente. No interviene en gradientes ni selección.

Después de seleccionar el candidato, el MLP se vuelve a entrenar con el 85% inicial (train + validation). El holdout final informa dos evaluaciones distintas:

- **Un paso adelante:** predice cada día usando los días reales anteriores disponibles hasta ese punto.
- **Horizonte completo:** backtest rolling-origin recursivo, con ventanas no solapadas de 7 o 14 días. En cada origen se pronostica toda la ventana sin alimentar valores reales futuros dentro de ella. Los días reales solo pueden incorporarse al historial al comenzar el siguiente origen. Se excluye cualquier ventana final incompleta.

Se reportan MAE, RMSE y WAPE agregados y por día de adelanto para ambos modelos. La selección del candidato sigue usando exclusivamente validation; el holdout no selecciona ni reentrena modelos.

## Contrato de entrada

Cada fila debe contener:
- `branch_id`: entero positivo.
- `product_id`: entero positivo.
- `sale_date`: fecha ISO `YYYY-MM-DD`.
- `units_sold`: número finito no negativo.

La serie debe contener de 84 a 366 días consecutivos, sin duplicados, para un solo producto y sucursal. Para evaluar el horizonte completo, se requieren al menos 84 días para 7 días y 94 días para 14 días, de modo que validation y holdout contengan al menos una ventana completa del horizonte. Los días ausentes no se convierten en cero. La autorización del usuario, la pertenencia tenant y la procedencia de la fuente deben verificarse antes de invocar el entrenador.

## Ejecución aislada

Instalar únicamente en el entorno de entrenamiento:

```bash
python -m pip install -r requirements-neural.txt
```

Ejemplo desde código Python, una vez construida una serie autorizada:

```python
from src.pri_neural_engine import run_demand_model_experiment

result = run_demand_model_experiment(
    authorized_daily_rows,
    horizon_days=7,
    epochs=250,
    seed=42,
)
```

También existe un CLI local para un CSV preparado con las cuatro columnas exactas:

```csv
branch_id,product_id,sale_date,units_sold
12,99,2026-01-01,3
12,99,2026-01-02,5
```

Ejecutar desde la raíz del repositorio:

```bash
python tools/pri_neural_engine/train_demand_from_csv.py --input ./datos/serie_diaria.csv --output ./resultados/experimento.json --horizon 7 --epochs 250 --seed 42
```

El CLI acepta un CSV UTF-8 de hasta 2 MB y máximo 366 filas; el entrenador exige entre 84 y 366 días consecutivos.

El módulo no consulta Supabase, no llama a servicios externos y no escribe datos comerciales. El CLI solo lee el CSV local y escribe el informe JSON solicitado. Devuelve métricas de validación, métricas de holdout a un paso y métricas de backtest recursivo por horizonte, pronóstico seleccionado, huella del dataset y artefacto PyTorch serializado en memoria. La persistencia, versionado y despliegue del artefacto requieren un flujo posterior con controles tenant-safe.

## Interpretación y límites

- `selected_model_from_validation` refleja el candidato seleccionado solo con validation.
- `final_holdout` contiene métricas de un paso adelante; `final_holdout_horizon_backtest` contiene la evaluación recursiva del horizonte completo y métricas por lead day.
- El backtest de horizonte usa ventanas no solapadas; con el mínimo de observaciones puede haber una sola ventana. La cantidad de orígenes y observaciones puntuadas se informa explícitamente.
- Si el MLP no mejora MAE en validation, el pronóstico seleccionado usa `seasonal_naive_7`.
- El campo `data_classification` se establece como `caller_supplied_unverified`; el módulo no autentica ni demuestra que los datos sean reales o estén autorizados.
- El artefacto no se activa ni se guarda automáticamente.
- El entrenamiento con fixtures sintéticos demuestra funcionamiento técnico, no precisión comercial.
- Este módulo no implementa reentrenamiento programado, monitoreo de deriva ni despliegue automático.



## PRI Intelligence: paquete combinado de análisis de producto

`src/pri_intelligence/analysis_bundle.py` añade una orquestación pura que combina:
- detección estadística de picos/caídas sobre días observados;
- pronóstico experimental de demanda mediante los baselines deterministas ya existentes;
- alcance común organización/sucursal/producto y clasificación explícita de procedencia.

Si la historia no alcanza los requisitos del motor de pronóstico, el paquete conserva el diagnóstico de anomalías y devuelve `insufficient_data` para el pronóstico. No completa días ausentes con cero ni mezcla productos/sucursales. El bundle es solo una función de composición sobre filas previamente autorizadas; no consulta Supabase, no valida permisos, no se conecta al dashboard y no persiste resultados.

## Integración con PRI AI Core (contrato, no activación)

`src/pri_neural_engine/analytical_adapter.py` convierte un experimento offline en un `AnalyticalResult` inmutable de `src.pri_ai_core.contracts`. El resultado conserva alcance de organización/sucursal/producto, horizonte y fechas, métricas de validation/holdout, huellas SHA-256 y clasificación de procedencia.

El adaptador:
- marca el resultado como `experimental`;
- conserva `synthetic` o `caller_supplied_not_verified` según la clasificación de entrada;
- requiere que el identificador de organización lo entregue un llamador backend confiable;
- no expone el contenido serializado/base64 del artefacto;
- no consulta datos, no autentica, no autoriza, no persiste y no activa modelos.

Este puente hace interoperables los resultados del Neural Engine con el contrato analítico común. No registra todavía una herramienta invocable por Gemini ni una capacidad de producción: la autorización y la lectura de datos deben implementarse en un handler confiable separado.

## Dependencias y CI

PyTorch permanece en `requirements-neural.txt`, fuera de las dependencias de Streamlit. Las pruebas se ejecutan mediante el workflow CPU existente `.github/workflows/pri-neural-engine-tests.yml`.


## Demostración y ciclo de vida local de candidatos

Ejecutar una demostración reproducible con una serie generada artificialmente:

```bash
python tools/pri_neural_engine/run_synthetic_demand_demo.py --days 140 --horizon 7 --epochs 150 --output ./pri_neural_engine_demo.json --registry ./pri_neural_engine_demo_registry.jsonl
```

La demostración genera una serie sintética determinista, entrena/evalúa el modelo, crea metadatos del candidato y añade el registro a un JSONL local. No utiliza ventas reales, Supabase, red ni servicios externos. El resultado lleva la marca `DEMO_ONLY_SYNTHETIC_DATA_NOT_REAL_RETAIL_PERFORMANCE`.

`src/pri_neural_engine/model_lifecycle.py` registra huellas del dataset y artefacto, alcance producto/sucursal, métricas de validation y métricas de holdout solo informativas. El umbral de promoción se calcula con validation; el holdout no participa en selección. Los candidatos con datos sintéticos o sin autorización/procedencia verificada quedan bloqueados. Incluso un candidato elegible solo queda `awaiting_human_approval`: no existe activación automática.

El registro JSONL es local, append-only e idempotente por `candidate_id`; no es un registro de modelos de producción. La verificación de autorización debe realizarla el sistema llamador de confianza: este módulo no autentica identidades ni puede probar por sí mismo la procedencia de los datos. No se deben considerar los metadatos suministrados por el caller como una certificación criptográfica.
