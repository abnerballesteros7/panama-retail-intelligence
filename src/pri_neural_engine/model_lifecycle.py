"""Local candidate registry and promotion gates for PRI Neural Engine.

This module is deliberately storage-agnostic: callers choose a local path for
JSONL persistence. It never activates a model or connects to production.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import math
import json
from pathlib import Path
from typing import Any


def build_candidate_record(
    experiment: dict[str, Any],
    *,
    data_classification: str | None = None,
    minimum_validation_improvement: float = 0.01,
) -> dict[str, Any]:
    """Create auditable candidate metadata; never approve or activate it."""
    if not isinstance(experiment, dict):
        raise ValueError("experiment debe ser un objeto.")
    if not 0 <= minimum_validation_improvement < 1:
        raise ValueError("minimum_validation_improvement debe estar entre 0 y 1.")

    classification = data_classification or experiment.get("experiment", {}).get(
        "data_classification", "caller_supplied_unverified"
    )
    allowed = {"synthetic_demo", "caller_supplied_unverified"}
    if classification == "verified_authorized_real":
        raise ValueError(
            "La verificación de autorización requiere un flujo backend confiable; "
            "el registro local no puede certificarla."
        )
    if classification not in allowed:
        raise ValueError("Clasificación de datos no reconocida.")

    dataset = experiment.get("dataset", {})
    evaluation = experiment.get("evaluation", {})
    validation = evaluation.get("validation", {})
    neural = validation.get("neural_mlp", {})
    baseline = validation.get("seasonal_naive_7", {})
    artifact = experiment.get("model_artifact", {})
    fingerprint = dataset.get("fingerprint", {}).get("value")
    required_metrics = (neural.get("mae"), baseline.get("mae"))
    if not isinstance(fingerprint, str) or len(fingerprint) != 64 or any(
        character not in "0123456789abcdef" for character in fingerprint.lower()
    ):
        raise ValueError("Falta una huella SHA-256 válida del dataset.")
    artifact_hash = artifact.get("sha256")
    if not isinstance(artifact_hash, str) or len(artifact_hash) != 64 or any(
        character not in "0123456789abcdef" for character in artifact_hash.lower()
    ):
        raise ValueError("Falta una huella SHA-256 válida del artefacto.")
    if any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        for value in required_metrics
    ):
        raise ValueError("Faltan métricas MAE finitas y válidas para la comparación.")
    if any(value < 0 for value in required_metrics):
        raise ValueError("Las métricas MAE no pueden ser negativas.")

    neural_mae, baseline_mae = required_metrics
    improvement = (
        (baseline_mae - neural_mae) / baseline_mae if baseline_mae > 0
        else (1.0 if neural_mae == 0 else 0.0)
    )
    # This local registry has no authenticated authorization verifier. A
    # caller-provided label or boolean must never make a candidate eligible.
    verified = False
    enough_history = dataset.get("rows", 0) >= 84
    quality_gate = (
        neural_mae < baseline_mae
        and improvement >= minimum_validation_improvement
    )
    eligible = verified and enough_history and quality_gate

    identity = {
        "model_version": experiment.get("experiment", {}).get("model_version"),
        "dataset_fingerprint": fingerprint,
        "artifact_sha256": artifact["sha256"],
        "scope": experiment.get("scope", {}),
    }
    candidate_id = sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "candidate_id": candidate_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_version": identity["model_version"],
        "scope": identity["scope"],
        "dataset": {
            "rows": dataset.get("rows"),
            "start_date": dataset.get("start_date"),
            "end_date": dataset.get("end_date"),
            "fingerprint_sha256": fingerprint,
            "classification": classification,
        },
        "artifact": {
            "format": artifact.get("format"),
            "sha256": artifact["sha256"],
        },
        "validation": {
            "neural_mlp_mae": neural_mae,
            "baseline_mae": baseline_mae,
            "relative_improvement": round(improvement, 6),
            "minimum_required_improvement": minimum_validation_improvement,
        },
        "final_holdout_report_only": evaluation.get("final_holdout", {}),
        "decision": {
            "status": "awaiting_human_approval" if eligible else "blocked",
            "promotion_eligible": eligible,
            "activation_approved": False,
            "activation_performed": False,
            "reasons": _decision_reasons(
                verified, enough_history, quality_gate, classification
            ),
        },
        "safety": {
            "automatic_activation": False,
            "production_database_write": False,
            "holdout_used_for_model_selection": False,
        },
    }


def _decision_reasons(
    verified: bool, enough_history: bool, quality_gate: bool, classification: str
) -> list[str]:
    reasons = []
    if not verified:
        reasons.append("La procedencia y autorización de datos reales no están verificadas.")
    if not enough_history:
        reasons.append("La historia disponible no alcanza 84 observaciones.")
    if not quality_gate:
        reasons.append("El MLP no supera el umbral de mejora en validation.")
    if classification == "synthetic_demo":
        reasons.append("Los datos simulados solo permiten demostrar el flujo técnico.")
    reasons.append(
        "La autorización debe verificarse fuera del registro local mediante un flujo backend confiable."
    )
    return reasons


def append_candidate_record(path: str | Path, record: dict[str, Any]) -> bool:
    """Append one candidate to a local JSONL registry; duplicate IDs are ignored.

    Returns True when appended and False when the exact candidate already exists.
    This is local file persistence, not a production model registry.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    candidate_id = record.get("candidate_id")
    if not isinstance(candidate_id, str) or len(candidate_id) != 64:
        raise ValueError("candidate_id debe ser una huella SHA-256.")
    if target.exists():
        if target.stat().st_size > 10 * 1024 * 1024:
            raise ValueError("El registro local supera el límite de 10 MB.")
        for line in target.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                existing = json.loads(line)
            except json.JSONDecodeError:
                raise ValueError("El registro local contiene una línea JSON inválida.") from None
            if existing.get("candidate_id") == candidate_id:
                return False
    with target.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False))
        handle.write("\n")
    return True
