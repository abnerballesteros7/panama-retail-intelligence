"""Local, offline CLI for training PRI Neural Engine from a prepared CSV."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pri_neural_engine.demand_training import run_demand_model_experiment  # noqa: E402


MAX_INPUT_BYTES = 2 * 1024 * 1024
REQUIRED_COLUMNS = {"branch_id", "product_id", "sale_date", "units_sold"}


def load_daily_series_csv(path: str | Path) -> list[dict[str, Any]]:
    """Read a prepared one-branch/one-product CSV without network access."""
    source = Path(path)
    if not source.is_file():
        raise ValueError("No se encontró el archivo CSV indicado.")
    if source.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("El CSV supera el límite local de 2 MB.")
    try:
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError("El CSV no contiene encabezados.")
            headers = {str(name).strip() for name in reader.fieldnames if name}
            missing = REQUIRED_COLUMNS - headers
            if missing:
                raise ValueError(
                    "Faltan columnas requeridas: " + ", ".join(sorted(missing))
                )
            rows = []
            for index, raw in enumerate(reader, start=2):
                try:
                    rows.append({
                        "branch_id": int(raw["branch_id"]),
                        "product_id": int(raw["product_id"]),
                        "sale_date": str(raw["sale_date"]).strip(),
                        "units_sold": float(raw["units_sold"]),
                    })
                except (TypeError, ValueError, KeyError, OverflowError):
                    raise ValueError(
                        f"La fila {index} contiene valores no válidos."
                    ) from None
                if len(rows) > 366:
                    raise ValueError("El CSV no puede superar 366 filas diarias.")
    except UnicodeDecodeError:
        raise ValueError("El CSV debe estar codificado en UTF-8.") from None
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Entrena y evalúa un candidato de PRI Neural Engine localmente."
    )
    parser.add_argument("--input", required=True, help="CSV preparado de una serie diaria.")
    parser.add_argument("--output", required=True, help="Ruta JSON de salida.")
    parser.add_argument("--horizon", type=int, choices=(7, 14), default=7)
    parser.add_argument("--epochs", type=int, default=250)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    if input_path == output_path:
        parser.error("El archivo de salida no puede sobrescribir el CSV de entrada.")

    rows = load_daily_series_csv(input_path)
    result = run_demand_model_experiment(
        rows,
        horizon_days=args.horizon,
        epochs=args.epochs,
        seed=args.seed,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(
        "Experimento completado. "
        f"Modelo seleccionado: {result['evaluation']['selected_model_from_validation']}. "
        f"Holdout MAE MLP: {result['evaluation']['final_holdout']['neural_mlp']['mae']}; "
        f"baseline: {result['evaluation']['final_holdout']['seasonal_naive_7']['mae']}. "
        f"Resultado: {output_path}"
    )
    print(
        "Aviso: el archivo se clasificó como caller_supplied_unverified; "
        "esto no demuestra procedencia ni precisión comercial."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
