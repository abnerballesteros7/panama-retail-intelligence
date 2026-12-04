# PRI Neural Engine — primer entorno offline

**Estado:** foundation experimental; no productivo.  
**Fecha:** 4 de diciembre de 2026.

## Qué se implementó

El primer espacio de experimentación de PRI Neural Engine está separado del runtime de Streamlit:

- Paquete Python: `src/pri_neural_engine/`.
- Harness reproducible: `run_synthetic_demand_experiment`.
- Generador determinista de una serie diaria sintética.
- Evaluación mediante los baselines existentes de PRI Forecasting, con selección temporal y holdout final.
- Manifiesto JSON con clasificación de datos, huella SHA-256, métricas, horizonte y limitaciones.
- CLI: `tools/pri_neural_engine/run_synthetic_experiment.py`.
- Pruebas unitarias sin red, Supabase, proveedores externos ni datos de clientes.

## Ejecutar

Desde la raíz del repositorio:

```bash
python -m pytest -q tests/test_pri_neural_engine_experiments.py
python tools/pri_neural_engine/run_synthetic_experiment.py --output artifacts/pri-neural-experiment.json
```

Para un horizonte de 14 días:

```bash
python tools/pri_neural_engine/run_synthetic_experiment.py --horizon 14 --output artifacts/pri-neural-experiment-14d.json
```

Los archivos bajo `artifacts/` son resultados locales de experimentos; no deben incluir datos de clientes ni subirse al repositorio si contienen información sensible.

## Qué NO hace todavía

- No instala ni importa PyTorch, scikit-learn o Transformers.
- No entrena una red neuronal.
- No consulta datos reales ni Supabase.
- No genera predicciones comerciales.
- No modifica PRI AI, Streamlit, dependencias de producción ni infraestructura.

Este primer paso valida el ciclo reproducible de experimento antes de añadir dependencias de ML. PyTorch se incorporará en una fase posterior, como dependencia opcional del entorno de entrenamiento, después de definir el primer caso de uso y sus baselines.
