"""Run PRI Neural Engine's offline synthetic demand experiment.

Example:
    python tools/pri_neural_engine/run_synthetic_experiment.py --output artifacts/pri-neural-experiment.json

The output contains synthetic data metadata and evaluation results only.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from src.pri_neural_engine import run_synthetic_demand_experiment  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="PRI Neural Engine: experimento sintético offline")
    parser.add_argument("--output", type=Path, required=True, help="Ruta del JSON de resultados")
    parser.add_argument("--days", type=int, default=56, help="Días sintéticos (56–366)")
    parser.add_argument("--horizon", type=int, choices=(7, 14), default=7, help="Horizonte de pronóstico")
    args = parser.parse_args()

    result = run_synthetic_demand_experiment(days=args.days, horizon_days=args.horizon)
    output_path = args.output if args.output.is_absolute() else REPOSITORY_ROOT / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"Experimento sintético guardado en: {output_path}")
    print(f"Baseline seleccionado: {result['evaluation']['selected_baseline']}")
    print("Clasificación de datos: synthetic_only (no usar como precisión comercial)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
