"""Reproducible provenance envelope for experimental forecast evaluations.

All build/runtime identifiers are explicit caller inputs. Missing values remain
"unknown"; this module never guesses a Git revision, dependency lock, or image.
"""
from __future__ import annotations

from hashlib import sha256
import json
import re
from typing import Any


ARTIFACT_SCHEMA = "pri_forecast_evaluation_artifact_v1"
_UNKNOWN = "unknown"
_HEX_64 = re.compile(r"^[0-9a-f]{64}$")
_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_PYTHON_VERSION = re.compile(r"^\\d+\\.\\d+\\.\\d+$")
_IMAGE_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")


class EvaluationArtifactError(ValueError):
    """Raised when a supplied evaluation or provenance identifier is invalid."""


def _canonical_sha256(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def _required_fingerprint(
    result: dict[str, Any], field: str
) -> str:
    fingerprint = result.get(field)
    if not isinstance(fingerprint, dict):
        raise EvaluationArtifactError(f"{field} debe ser una huella SHA-256 válida.")
    if fingerprint.get("algorithm") != "sha256":
        raise EvaluationArtifactError(f"{field} debe usar SHA-256.")
    value = fingerprint.get("value")
    if not isinstance(value, str) or not _HEX_64.fullmatch(value):
        raise EvaluationArtifactError(f"{field} debe contener 64 caracteres hexadecimales.")
    return value


def _optional_identifier(
    value: Any, *, field: str, pattern: re.Pattern[str], prefix: str = ""
) -> str:
    if value is None or value == "":
        return _UNKNOWN
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise EvaluationArtifactError(f"{field} tiene un formato inválido.")
    return f"{prefix}{value}"


def build_evaluation_artifact(
    result: dict[str, Any],
    *,
    source_revision: str | None = None,
    dependency_lock_sha256: str | None = None,
    runtime_python: str | None = None,
    container_image_digest: str | None = None,
) -> dict[str, Any]:
    """Build a canonical provenance envelope around one forecast evaluation.

    The returned envelope identifies the inputs, evaluation contract, output,
    and explicitly supplied build/runtime identifiers. It does not store the
    source dataset, prove identifier authenticity, or guarantee bitwise replay.
    """
    if not isinstance(result, dict):
        raise EvaluationArtifactError("result debe ser un objeto de evaluación.")

    dataset = _required_fingerprint(result, "dataset_fingerprint")
    evaluation = _required_fingerprint(result, "evaluation_fingerprint")
    output = _required_fingerprint(result, "result_fingerprint")

    provenance = {
        "source_revision": _optional_identifier(
            source_revision, field="source_revision", pattern=_REVISION
        ),
        "dependency_lock_sha256": _optional_identifier(
            dependency_lock_sha256,
            field="dependency_lock_sha256",
            pattern=_HEX_64,
        ),
        "runtime_python": _optional_identifier(
            runtime_python, field="runtime_python", pattern=_PYTHON_VERSION
        ),
        "container_image_digest": _optional_identifier(
            container_image_digest,
            field="container_image_digest",
            pattern=_IMAGE_DIGEST,
        ),
    }
    missing = [name for name, value in provenance.items() if value == _UNKNOWN]
    payload = {
        "schema": ARTIFACT_SCHEMA,
        "dataset_fingerprint": dataset,
        "evaluation_fingerprint": evaluation,
        "result_fingerprint": output,
        "execution_provenance": provenance,
        "provenance_status": "complete" if not missing else "partial",
        "missing_provenance_fields": missing,
        "identifier_trust": "caller_supplied_not_independently_verified",
    }
    return {
        **payload,
        "artifact_fingerprint": {
            "algorithm": "sha256",
            "canonicalization": ARTIFACT_SCHEMA,
            "value": _canonical_sha256(payload),
        },
    }
