"""Run an offline PRI Neural Engine demonstration using synthetic data only."""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pri_neural_engine.demand_training import run_demand_model_experiment
from src.pri_neural_engine.model_lifecycle import (
    append_candidate_record,
    build_candidate_record,
)


def synthetic_daily_series(days: int = 140, seed: int = 2026) -> list[dict]:
    if isinstance(days, bool) or not isinstance(days, int) or not 84 <= days <= 366:
        raise ValueError("La demostración requiere entre 84 y 366 días.")
    rng = random.Random(seed)
    start = date(2026, 1, 1)
    weekly = (0.0, 1.2, 2.0, 0.8, 2.8, 4.1, 1.6)
    rows = []
    for index in range(days):
        trend = 22 + 0.035 * index
        seasonality = weekly[index % 7] + 1.8 * math.sin(index / 18)
        noise = rng.uniform(-1.2, 1.2)
        rows.append({
            "branch_id": 999001,
            "product_id": 999001,
            "sale_date": (start + timedelta(days=index)).isoformat(),
            "units_sold": round(max(0.0, trend + seasonality + noise), 3),
        })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Demostración offline con datos sintéticos; no representa ventas reales."
    )
    parser.add_argument("--output", default="./pri_neural_engine_demo.json")
    parser.add_argument("--registry", default="./pri_neural_engine_demo_registry.jsonl")
    parser.add_argument("--days", type=int, default=140)
    parser.add_argument("--horizon", type=int, choices=(7, 14), default=7)
    parser.add_argument("--epochs", type=int, default=150)
    args = parser.parse_args()

    rows = synthetic_daily_series(args.days)
    experiment = run_demand_model_experiment(
        rows, horizon_days=args.horizon, epochs=args.epochs, seed=42
    )
    candidate = build_candidate_record(
        experiment, data_classification="synthetic_demo"
    )
    appended = append_candidate_record(args.registry, candidate)
    report = {
        "notice": "DEMO_ONLY_SYNTHETIC_DATA_NOT_REAL_RETAIL_PERFORMANCE",
        "experiment": experiment,
        "candidate": candidate,
        "registry": {
            "path": str(Path(args.registry).resolve()),
            "new_record_appended": appended,
            "production_registry": False,
        },
    }
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print("PRI Neural Engine — DEMOSTRACIÓN CON DATOS SIMULADOS")
    print(f"Modelo elegido por validation: {experiment['evaluation']['selected_model_from_validation']}")
    print(f"Pronóstico ilustrativo ({args.horizon} días): {experiment['forecast']['units']}")
    print(f"Estado del candidato: {candidate['decision']['status']}")
    print("Activación automática: DESHABILITADA")
    print("Precisión comercial: NO EVALUADA (no son datos reales)")
    print(f"Informe: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
