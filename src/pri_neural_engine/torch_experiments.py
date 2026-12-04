"""Optional PyTorch MLP experiment for synthetic daily demand.

This module is deliberately isolated from the Streamlit runtime. It imports
PyTorch only when the experiment is called and never reads customer data.
"""
from __future__ import annotations

import math
from typing import Any

from .experiments import build_synthetic_demand_series, _fingerprint


def _torch_modules():
    try:
        import torch
        from torch import nn
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch no está instalado. Instala requirements-neural.txt "
            "en el entorno aislado de entrenamiento."
        ) from exc
    return torch, nn


def run_synthetic_torch_demand_experiment(
    *,
    start_date: str = "2026-01-01",
    branch_id: int = 900001,
    product_id: int = 900001,
    days: int = 120,
    horizon_days: int = 7,
    epochs: int = 250,
    seed: int = 42,
) -> dict[str, Any]:
    """Train a tiny CPU MLP on synthetic lag features and evaluate chronologically.

    This is a technical learning-loop demonstration, not a production forecast.
    """
    if isinstance(horizon_days, bool) or not isinstance(horizon_days, int) or horizon_days not in (7, 14):
        raise ValueError("horizon_days debe ser 7 o 14.")
    if isinstance(epochs, bool) or not isinstance(epochs, int) or not 20 <= epochs <= 1000:
        raise ValueError("epochs debe ser un entero entre 20 y 1000.")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed debe ser un entero no negativo.")
    if isinstance(days, bool) or not isinstance(days, int) or days < max(84, horizon_days * 4) or days > 366:
        raise ValueError("days debe ser un entero entre 84 y 366 para este experimento.")

    torch, nn = _torch_modules()
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    try:
        torch.use_deterministic_algorithms(True)
    except Exception:
        pass

    rows = build_synthetic_demand_series(
        start_date=start_date,
        branch_id=branch_id,
        product_id=product_id,
        days=days,
    )
    values = [float(row["units_sold"]) for row in rows]
    window = 7
    split = int(len(values) * 0.8)
    train_x = [values[index-window:index] for index in range(window, split)]
    train_y = [values[index] for index in range(window, split)]
    test_x = [values[index-window:index] for index in range(split, len(values))]
    test_y = [values[index] for index in range(split, len(values))]
    if len(train_x) < 20 or len(test_x) < horizon_days:
        raise ValueError("No hay suficientes observaciones para entrenamiento y holdout.")

    x_tensor = torch.tensor(train_x, dtype=torch.float32)
    y_tensor = torch.tensor(train_y, dtype=torch.float32).reshape(-1, 1)
    test_tensor = torch.tensor(test_x, dtype=torch.float32)
    target_tensor = torch.tensor(test_y, dtype=torch.float32)

    class DemandMLP(nn.Module):
        def __init__(self):
            super().__init__()
            self.layers = nn.Sequential(
                nn.Linear(window, 16),
                nn.ReLU(),
                nn.Linear(16, 8),
                nn.ReLU(),
                nn.Linear(8, 1),
            )

        def forward(self, values):
            return self.layers(values)

    model = DemandMLP()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
    loss_function = nn.MSELoss()
    model.train()
    for _ in range(epochs):
        optimizer.zero_grad()
        loss = loss_function(model(x_tensor), y_tensor)
        loss.backward()
        optimizer.step()

    model.eval()
    with torch.no_grad():
        holdout_predictions = model(test_tensor).reshape(-1).tolist()
    holdout_predictions = [float(value) for value in holdout_predictions]
    holdout_actual = [float(value) for value in target_tensor.tolist()]
    seasonal_predictions = [values[index-window] for index in range(split, len(values))]

    def metrics(actual, predicted):
        errors = [left - right for left, right in zip(actual, predicted)]
        return {
            "mae": round(sum(abs(value) for value in errors) / len(errors), 6),
            "rmse": round(math.sqrt(sum(value * value for value in errors) / len(errors)), 6),
        }

    forecast_values = values[-window:]
    forecast = []
    model.train(False)
    with torch.no_grad():
        for _ in range(horizon_days):
            next_value = float(model(torch.tensor([forecast_values[-window:]], dtype=torch.float32)).item())
            next_value = max(0.0, next_value)
            forecast.append(round(next_value, 3))
            forecast_values.append(next_value)

    dataset_fingerprint = _fingerprint({
        "schema": "pri_neural_engine_synthetic_dataset_v1",
        "records": rows,
    })
    result = {
        "experiment": {
            "engine_id": "pri_neural_engine_torch_mlp",
            "engine_version": "0.1.0",
            "model": "MLP(7-16-8-1)",
            "framework": f"pytorch-{torch.__version__}",
            "device": "cpu",
            "seed": seed,
            "epochs": epochs,
            "data_classification": "synthetic_only",
            "training_mode": "offline",
            "uses_customer_data": False,
            "uses_network": False,
            "writes_database": False,
        },
        "dataset": {
            "rows": len(rows),
            "train_rows": len(train_x),
            "holdout_rows": len(test_x),
            "start_date": rows[0]["sale_date"],
            "end_date": rows[-1]["sale_date"],
            "fingerprint": {"algorithm": "sha256", "value": dataset_fingerprint},
        },
        "evaluation": {
            "method": "chronological_80_20_holdout",
            "neural_mlp": metrics(holdout_actual, holdout_predictions),
            "seasonal_naive_7": metrics(holdout_actual, seasonal_predictions),
            "horizon_days": horizon_days,
        },
        "forecast": forecast,
        "limitations": [
            "Datos completamente sintéticos; no representan ningún supermercado.",
            "Una sola serie y un MLP pequeño; no es un modelo comercial validado.",
            "No incluye promociones, precios, feriados, inventario ni quiebres de stock.",
            "La métrica de holdout no garantiza rendimiento futuro.",
        ],
    }
    result["experiment_fingerprint"] = _fingerprint(result)
    return result
