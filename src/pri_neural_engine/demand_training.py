"""Offline supervised demand-model training for PRI Neural Engine.

The trainer accepts one already-authorized product/branch daily series. It
never reads files, queries services, persists artifacts, or authenticates a
caller. The caller must establish data authorization and provenance.
"""
from __future__ import annotations

from datetime import date, timedelta
from hashlib import sha256
import base64
import io
import json
import math
from typing import Any

from .torch_experiments import _torch_modules


MINIMUM_TRAINING_DAYS = 84
MAXIMUM_TRAINING_DAYS = 366
LAG_WINDOW_DAYS = 7
MODEL_VERSION = "pri_demand_mlp_v1"


def _canonical_fingerprint(payload: Any) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=True, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def _normalize_rows(rows: Any) -> tuple[int, int, list[tuple[date, float]]]:
    if not isinstance(rows, list) or not MINIMUM_TRAINING_DAYS <= len(rows) <= MAXIMUM_TRAINING_DAYS:
        raise ValueError(
            f"Se requieren entre {MINIMUM_TRAINING_DAYS} y "
            f"{MAXIMUM_TRAINING_DAYS} observaciones diarias."
        )
    normalized = []
    branches, products, seen = set(), set(), set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"La fila {index + 1} no es válida.")
        branch, product = row.get("branch_id"), row.get("product_id")
        if isinstance(branch, bool) or not isinstance(branch, int) or branch <= 0:
            raise ValueError("branch_id debe ser un entero positivo.")
        if isinstance(product, bool) or not isinstance(product, int) or product <= 0:
            raise ValueError("product_id debe ser un entero positivo.")
        raw_day = row.get("sale_date")
        try:
            day = date.fromisoformat(raw_day)
        except (TypeError, ValueError):
            raise ValueError("sale_date debe usar YYYY-MM-DD.") from None
        if day.isoformat() != raw_day:
            raise ValueError("sale_date debe usar YYYY-MM-DD.")
        raw_units = row.get("units_sold")
        if isinstance(raw_units, bool):
            raise ValueError("units_sold debe ser finito y no negativo.")
        try:
            units = float(raw_units)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("units_sold debe ser finito y no negativo.") from None
        if not math.isfinite(units) or units < 0:
            raise ValueError("units_sold debe ser finito y no negativo.")
        if day in seen:
            raise ValueError("La serie contiene fechas duplicadas.")
        seen.add(day)
        branches.add(branch)
        products.add(product)
        normalized.append((day, units))
    if len(branches) != 1 or len(products) != 1:
        raise ValueError("La serie debe pertenecer a una sola sucursal y producto.")
    normalized.sort(key=lambda item: item[0])
    if any(
        current[0] - previous[0] != timedelta(days=1)
        for previous, current in zip(normalized, normalized[1:])
    ):
        raise ValueError("La serie tiene fechas faltantes; no se asumirán como cero.")
    return next(iter(branches)), next(iter(products)), normalized


def _metrics(actual: list[float], predicted: list[float]) -> dict[str, float | None]:
    errors = [observed - estimate for observed, estimate in zip(actual, predicted)]
    mae = sum(abs(error) for error in errors) / len(errors)
    rmse = math.sqrt(sum(error * error for error in errors) / len(errors))
    total = sum(actual)
    return {
        "mae": round(mae, 6),
        "rmse": round(rmse, 6),
        "wape": round(sum(abs(error) for error in errors) / total, 6) if total else None,
        "bias_units_per_day": round(sum(errors) / len(errors), 6),
    }


def _run_demand_model_experiment_impl(
    rows: list[dict[str, Any]],
    *,
    horizon_days: int = 7,
    epochs: int = 250,
    seed: int = 42,
) -> dict[str, Any]:
    """Train an MLP on a chronological prefix and compare it with weekly naive.

    The holdout is never used for gradient updates or model selection.
    Evaluation reports rolling one-step-ahead metrics and a separate
    non-overlapping rolling-origin recursive backtest for the requested
    7/14-day horizon. Each horizon window is forecast without consuming its
    future actuals. This is an offline candidate experiment, not an autonomous
    production retraining or deployment system.
    """
    if isinstance(horizon_days, bool) or not isinstance(horizon_days, int) or horizon_days not in (7, 14):
        raise ValueError("horizon_days debe ser 7 o 14.")
    if isinstance(epochs, bool) or not isinstance(epochs, int) or not 20 <= epochs <= 1000:
        raise ValueError("epochs debe estar entre 20 y 1000.")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed debe ser un entero no negativo.")

    branch_id, product_id, normalized = _normalize_rows(rows)
    values = [units for _, units in normalized]
    minimum_rows_for_horizon = next(
        (
            count for count in range(MINIMUM_TRAINING_DAYS, MAXIMUM_TRAINING_DAYS + 1)
            if int(count * 0.15) >= horizon_days
            and count - int(count * 0.85) >= horizon_days
        ),
        MAXIMUM_TRAINING_DAYS + 1,
    )
    if len(values) < minimum_rows_for_horizon:
        raise ValueError(
            f"El horizonte de {horizon_days} días requiere al menos "
            f"{minimum_rows_for_horizon} observaciones para validation y holdout."
        )
    train_end = int(len(values) * 0.70)
    validation_end = int(len(values) * 0.85)
    validation_y = values[train_end:validation_end]
    holdout_y = values[validation_end:]

    torch, nn = _torch_modules()

    class DemandMLP(nn.Module):
        def __init__(self):
            super().__init__()
            self.layers = nn.Sequential(
                nn.Linear(LAG_WINDOW_DAYS, 16), nn.ReLU(),
                nn.Linear(16, 8), nn.ReLU(), nn.Linear(8, 1),
            )

        def forward(self, tensor):
            return self.layers(tensor)

    def fit_model(prefix: list[float], model_seed: int):
        train_x = [
            prefix[index-LAG_WINDOW_DAYS:index]
            for index in range(LAG_WINDOW_DAYS, len(prefix))
        ]
        train_y = prefix[LAG_WINDOW_DAYS:]
        if len(train_x) < 20:
            raise ValueError("No hay suficientes filas para entrenar el modelo.")
        mean = sum(train_y) / len(train_y)
        variance = sum((value - mean) ** 2 for value in train_y) / len(train_y)
        scale = max(math.sqrt(variance), 1.0)
        x_tensor = torch.tensor(
            [[(value - mean) / scale for value in window] for window in train_x],
            dtype=torch.float32,
        )
        y_tensor = torch.tensor(
            [[(value - mean) / scale] for value in train_y], dtype=torch.float32
        )
        # Seed only the CPU generator; the public wrapper restores its state.
        torch.random.default_generator.manual_seed(model_seed)
        model = DemandMLP()
        optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
        loss_fn = nn.MSELoss()
        model.train()
        for _ in range(epochs):
            optimizer.zero_grad()
            loss = loss_fn(model(x_tensor), y_tensor)
            loss.backward()
            optimizer.step()
        model.eval()
        return model, mean, scale, len(train_x)

    def predict_one_step(model, mean, scale, windows):
        tensor = torch.tensor(
            [[(value - mean) / scale for value in window] for window in windows],
            dtype=torch.float32,
        )
        with torch.no_grad():
            normalized = model(tensor).reshape(-1).tolist()
        return [max(0.0, float(value) * scale + mean) for value in normalized]

    # Select the candidate using validation only.
    selection_model, selection_mean, selection_scale, selection_train_rows = fit_model(
        values[:train_end], seed
    )
    validation_x = [
        values[index-LAG_WINDOW_DAYS:index]
        for index in range(train_end, validation_end)
    ]
    mlp_validation = predict_one_step(
        selection_model, selection_mean, selection_scale, validation_x
    )
    seasonal_validation = [
        values[index-LAG_WINDOW_DAYS]
        for index in range(train_end, validation_end)
    ]
    validation_metrics = {
        "neural_mlp": _metrics(validation_y, mlp_validation),
        "seasonal_naive_7": _metrics(validation_y, seasonal_validation),
    }
    selected_model = (
        MODEL_VERSION
        if validation_metrics["neural_mlp"]["mae"]
        < validation_metrics["seasonal_naive_7"]["mae"]
        else "seasonal_naive_7"
    )

    # Refit the chosen MLP candidate on train + validation, then evaluate once
    # on the untouched final chronological holdout.
    model, mean, scale, train_rows = fit_model(values[:validation_end], seed)
    holdout_x = [
        values[index-LAG_WINDOW_DAYS:index]
        for index in range(validation_end, len(values))
    ]
    mlp_holdout = predict_one_step(model, mean, scale, holdout_x)
    seasonal_holdout = [
        values[index-LAG_WINDOW_DAYS]
        for index in range(validation_end, len(values))
    ]
    holdout_metrics = {
        "neural_mlp": _metrics(holdout_y, mlp_holdout),
        "seasonal_naive_7": _metrics(holdout_y, seasonal_holdout),
    }

    # Multi-step rolling-origin backtest. Each origin predicts a complete
    # horizon recursively without consuming actual values from that window.
    # Actual observations may enter history only at the next, non-overlapping
    # origin. The final incomplete window is intentionally excluded.
    horizon_actual, horizon_mlp, horizon_seasonal = [], [], []
    horizon_by_lead = {}
    backtest_origins = []
    for origin in range(
        validation_end, len(values) - horizon_days + 1, horizon_days
    ):
        history = list(values[:origin])
        seasonal_history = list(values[:origin])
        mlp_window = []
        seasonal_window = []
        for lead in range(1, horizon_days + 1):
            features = torch.tensor(
                [[(value - mean) / scale for value in history[-LAG_WINDOW_DAYS:]]],
                dtype=torch.float32,
            )
            with torch.no_grad():
                normalized_prediction = float(model(features).item())
            mlp_value = max(0.0, normalized_prediction * scale + mean)
            seasonal_value = max(
                0.0, seasonal_history[-LAG_WINDOW_DAYS]
            )
            mlp_window.append(mlp_value)
            seasonal_window.append(seasonal_value)
            history.append(mlp_value)
            seasonal_history.append(seasonal_value)
        actual_window = values[origin:origin + horizon_days]
        horizon_actual.extend(actual_window)
        horizon_mlp.extend(mlp_window)
        horizon_seasonal.extend(seasonal_window)
        backtest_origins.append({
            "origin_date": normalized[origin - 1][0].isoformat(),
            "target_start_date": normalized[origin][0].isoformat(),
            "target_end_date": normalized[origin + horizon_days - 1][0].isoformat(),
        })
        for lead in range(horizon_days):
            lead_key = str(lead + 1)
            bucket = horizon_by_lead.setdefault(
                lead_key, {"actual": [], "neural_mlp": [], "seasonal_naive_7": []}
            )
            bucket["actual"].append(actual_window[lead])
            bucket["neural_mlp"].append(mlp_window[lead])
            bucket["seasonal_naive_7"].append(seasonal_window[lead])

    horizon_backtest = {
        "protocol": "non_overlapping_rolling_origin_recursive_forecast",
        "horizon_days": horizon_days,
        "origins_count": len(backtest_origins),
        "origins": backtest_origins,
        "scored_observations": len(horizon_actual),
        "neural_mlp": _metrics(horizon_actual, horizon_mlp),
        "seasonal_naive_7": _metrics(horizon_actual, horizon_seasonal),
        "by_lead_day": {
            lead: {
                "neural_mlp": _metrics(bucket["actual"], bucket["neural_mlp"]),
                "seasonal_naive_7": _metrics(bucket["actual"], bucket["seasonal_naive_7"]),
            }
            for lead, bucket in horizon_by_lead.items()
        },
    }

    future_values = list(values)
    mlp_forecast = []
    with torch.no_grad():
        for _ in range(horizon_days):
            features = torch.tensor(
                [[(value - mean) / scale for value in future_values[-LAG_WINDOW_DAYS:]]],
                dtype=torch.float32,
            )
            next_value = max(0.0, float(model(features).item()) * scale + mean)
            mlp_forecast.append(round(next_value, 3))
            future_values.append(next_value)
    seasonal_forecast = [
        round(values[-LAG_WINDOW_DAYS + (index % LAG_WINDOW_DAYS)], 3)
        for index in range(horizon_days)
    ]
    selected_forecast = mlp_forecast if selected_model == MODEL_VERSION else seasonal_forecast

    buffer = io.BytesIO()
    torch.save(model.state_dict(), buffer)
    artifact_bytes = buffer.getvalue()
    dataset_fingerprint = _canonical_fingerprint({
        "schema": "pri_neural_engine_daily_series_v1",
        "branch_id": branch_id,
        "product_id": product_id,
        "records": [
            {"sale_date": day.isoformat(), "units_sold": units}
            for day, units in normalized
        ],
    })
    return {
        "experiment": {
            "engine_id": "pri_neural_engine_demand_training",
            "engine_version": "0.2.0",
            "model_version": MODEL_VERSION,
            "framework": f"pytorch-{torch.__version__}",
            "device": "cpu",
            "seed": seed,
            "epochs": epochs,
            "training_mode": "offline",
            "data_classification": "caller_supplied_unverified",
            "customer_data_authorization_verified": False,
            "database_writes": False,
            "network_calls": False,
        },
        "scope": {"branch_id": branch_id, "product_id": product_id},
        "dataset": {
            "rows": len(normalized),
            "train_rows": selection_train_rows,
            "validation_rows": len(validation_y),
            "holdout_rows": len(holdout_y),
            "final_fit_rows": train_rows,
            "start_date": normalized[0][0].isoformat(),
            "end_date": normalized[-1][0].isoformat(),
            "validation_start_date": normalized[train_end][0].isoformat(),
            "holdout_start_date": normalized[validation_end][0].isoformat(),
            "fingerprint": {"algorithm": "sha256", "value": dataset_fingerprint},
        },
        "evaluation": {
            "method": "chronological_70_15_15_train_validation_final_holdout",
            "holdout_protocol": "rolling_one_step_ahead_using_observed_prior_days",
            "forecast_horizon_days": horizon_days,
            "forecast_horizon_evaluated_on_holdout": True,
            "horizon_backtest_protocol": "non_overlapping_rolling_origin_recursive_forecast",
            "minimum_rows_for_requested_horizon": minimum_rows_for_horizon,
            "validation": validation_metrics,
            "final_holdout": holdout_metrics,
            "final_holdout_horizon_backtest": horizon_backtest,
            "selected_model_from_validation": selected_model,
            "mlp_improved_over_baseline_on_validation": selected_model == MODEL_VERSION,
        },
        "forecast": {
            "horizon_days": horizon_days,
            "selected_model": selected_model,
            "units": selected_forecast,
            "candidate_mlp_units": mlp_forecast,
            "baseline_units": seasonal_forecast,
        },
        "model_artifact": {
            "format": "pytorch_state_dict_base64",
            "architecture": "MLP(7-16-8-1)",
            "sha256": sha256(artifact_bytes).hexdigest(),
            "content_base64": base64.b64encode(artifact_bytes).decode("ascii"),
        },
        "limitations": [
            "El llamador debe verificar autorización, tenant y procedencia antes de entregar datos.",
            "La validación selecciona el candidato; el holdout final permanece fuera de selección y entrenamiento.",
            "El artefacto es un candidato offline; no se guarda ni despliega automáticamente.",
            "El resultado no certifica precisión comercial ni reemplaza baselines.",
            "No se incluyen promociones, precios, festivos, devoluciones ni quiebres de stock.",
        ],
    }



def run_demand_model_experiment(
    rows: list[dict[str, Any]],
    *,
    horizon_days: int = 7,
    epochs: int = 250,
    seed: int = 42,
) -> dict[str, Any]:
    """Run the offline experiment without leaking PyTorch global settings.

    PyTorch thread count, deterministic-algorithm mode, and CPU RNG state are
    process-global. Preserve and restore them so invoking PRI's trainer from a
    shared application process does not alter unrelated workloads.
    """
    torch, _ = _torch_modules()
    previous_threads = torch.get_num_threads()
    previous_deterministic = torch.are_deterministic_algorithms_enabled()
    warn_only_getter = getattr(
        torch, "is_deterministic_algorithms_warn_only_enabled", None
    )
    previous_warn_only = warn_only_getter() if warn_only_getter else False
    previous_rng_state = torch.random.get_rng_state()

    try:
        torch.set_num_threads(1)
        torch.use_deterministic_algorithms(True)
        return _run_demand_model_experiment_impl(
            rows,
            horizon_days=horizon_days,
            epochs=epochs,
            seed=seed,
        )
    finally:
        torch.use_deterministic_algorithms(
            previous_deterministic, warn_only=previous_warn_only
        )
        torch.set_num_threads(previous_threads)
        torch.random.set_rng_state(previous_rng_state)
