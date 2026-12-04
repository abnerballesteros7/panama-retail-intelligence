# PRI Neural Engine — entorno experimental offline

**Estado:** foundation experimental; no productivo.  
**Fecha:** 4 de diciembre de 2026.

## Qué se implementó

El espacio de experimentación de PRI Neural Engine está separado del runtime de Streamlit:

- Harness reproducible con baselines deterministas de PRI Forecasting.
- Generador determinista de series diarias explícitamente sintéticas.
- Manifiesto JSON con clasificación de datos, huellas SHA-256, métricas y limitaciones.
- Experimento opcional de aprendizaje con una red MLP pequeña en PyTorch.
- Separación temporal 80/20 para entrenamiento y holdout; comparación con baseline estacional de 7 días.
- Entrenamiento CPU con semilla configurable, sin llamadas de red ni acceso a Supabase.
- CLI independiente para los experimentos baseline y PyTorch.
- Pruebas del contrato PyTorch que se omiten cuando el extra opcional no está instalado.

## Entorno aislado y ejecución

No instales PyTorch en el entorno de producción de Streamlit. Crea un entorno virtual local separado:

```bash
python -m venv .venv-neural
```

Actívalo y luego instala el extra opcional:

```bash
# Linux / WSL
source .venv-neural/bin/activate

# Windows PowerShell
# .venv-neural\\Scripts\\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements-neural.txt
```

Ejecuta el experimento MLP sintético:

```bash
python tools/pri_neural_engine/run_torch_experiment.py --output artifacts/pri-neural-torch.json
```

Parámetros configurables:

```bash
python tools/pri_neural_engine/run_torch_experiment.py --days 180 --horizon 14 --epochs 300 --seed 42 --output artifacts/pri-neural-torch-14d.json
```

El baseline sin PyTorch sigue disponible:

```bash
python tools/pri_neural_engine/run_synthetic_experiment.py --output artifacts/pri-neural-baseline.json
```

Pruebas:

```bash
python -m pytest -q tests/test_pri_neural_engine_experiments.py tests/test_pri_neural_engine_torch.py
```

## Alcance y seguridad

- El extra `requirements-neural.txt` no forma parte de `requirements.txt` de producción.
- La serie utilizada por esta implementación es sintética; no representa ventas reales de PRI ni de ningún cliente.
- El entrenamiento no consulta Supabase, APIs externas ni archivos de clientes.
- Los resultados incluyen comparación con baseline, pero no certifican precisión comercial.
- No se deben cargar datos reales hasta definir autorización, minimización, anonimización, procedencia y controles de aislamiento.
- Los archivos bajo `artifacts/` son resultados locales y no deben subirse si contienen información sensible.

## Limitaciones pendientes

- MLP de demostración con una sola serie y siete variables de rezago.
- No incluye promociones, precios, feriados, devoluciones, inventario ni quiebres de stock.
- No hay validación multi-producto/multi-sucursal ni evaluación con datos POS/ERP.
- No se ha seleccionado una arquitectura neuronal de producción ni un modelo para desplegar.
- No se debe habilitar este experimento como pronóstico comercial ni conectarlo al asistente hasta superar evaluación con evidencia autorizada y revisión técnica.
