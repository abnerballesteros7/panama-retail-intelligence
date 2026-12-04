"""Run the optional synthetic PyTorch experiment outside production."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pri_neural_engine.torch_experiments import (  # noqa: E402
    run_synthetic_torch_demand_experiment,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="PRI Neural Engine: entrenamiento MLP sintético offline"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--days", type=int, default=120)
    parser.add_argument("--horizon", type=int, choices=(7, 14), default=7)
    parser.add_argument("--epochs", type=int, default=250)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    result = run_synthetic_torch_demand_experiment(
        days=args.days,
        horizon_days=args.horizon,
        epochs=args.epochs,
        seed=args.seed,
    )
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"Experimento guardado: {output}")
    print(f"PyTorch: {result['experiment']['framework']}")
    print(f"Holdout MLP: {result['evaluation']['neural_mlp']}")
    print(f"Holdout naive: {result['evaluation']['seasonal_naive_7']}")
    print("Datos: synthetic_only · sin red · sin Supabase · sin datos de clientes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
