# PRI Neural Engine — entrenamiento offline de demanda v0.2

**Estado:** experimento offline; no habilitado como pronóstico comercial ni como tarea automática.

## Qué incorpora

`src.pri_neural_engine.demand_training.run_demand_model_experiment` entrena un MLP pequeño de CPU con una serie diaria de un producto y una sucursal. Compara el candidato neuronal con `seasonal_naive_7`.

La separación cronológica es:
- 70% inicial para entrenar el candidato y generar el primer modelo de validación.
- 15% siguiente para seleccionar entre MLP y baseline.
- 15% final reservado para evaluación independiente. No interviene en gradientes ni selección.

Después de seleccionar el candidato, el MLP se vuelve a entrenar con el 85% inicial (train + validation) y se mide una vez en el holdout final. El pronóstico futuro es recursivo y se limita a 7 o 14 días.

## Contrato de entrada

Cada fila debe contener:
- `branch_id`: entero positivo.
- `product_id`: entero positivo.
- `sale_date`: fecha ISO `YYYY-MM-DD`.
- `units_sold`: número finito no negativo.

La serie debe contener de 84 a 366 días consecutivos, sin duplicados, para un solo producto y sucursal. Los días ausentes no se convierten en cero. La autorización del usuario, la pertenencia tenant y la procedencia de la fuente deben verificarse antes de invocar el entrenador.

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
python tools/pri_neural_engine/train_demand_from_csv.py \\
  --input ./datos/serie_diaria.csv \\
  --output ./resultados/experimento.json \\
  --horizon 7 --epochs 250 --seed 42
```

El CLI acepta un CSV UTF-8 de hasta 2 MB y máximo 366 filas; el entrenador exige entre 84 y 366 días consecutivos.

El módulo no consulta Supabase, no llama a servicios externos y no escribe datos comerciales. El CLI solo lee el CSV local y escribe el informe JSON solicitado. Devuelve métricas de validación y holdout, pronóstico seleccionado, huella del dataset y artefacto PyTorch serializado en memoria. La persistencia, versionado y despliegue del artefacto requieren un flujo posterior con controles tenant-safe.

## Interpretación y límites

- `selected_model_from_validation` refleja el candidato seleccionado solo con validation.
- `final_holdout` mide una vez el candidato ya seleccionado y no debe usarse para volver a elegir modelos repetidamente.
- Si el MLP no mejora MAE en validation, el pronóstico seleccionado usa `seasonal_naive_7`.
- El campo `data_classification` se establece como `caller_supplied_unverified`; el módulo no autentica ni demuestra que los datos sean reales o estén autorizados.
- El artefacto no se activa ni se guarda automáticamente.
- El entrenamiento con fixtures sintéticos demuestra funcionamiento técnico, no precisión comercial.
- Este módulo no implementa reentrenamiento programado, monitoreo de deriva ni despliegue automático.

## Dependencias y CI

PyTorch permanece en `requirements-neural.txt`, fuera de las dependencias de Streamlit. Las pruebas se ejecutan mediante el workflow CPU existente `.github/workflows/pri-neural-engine-tests.yml`.
