"""Deterministic commercial-intelligence primitives for PRI."""

from .adapter import build_forecast_analytical_result
from .artifact_provenance import EvaluationArtifactError, build_evaluation_artifact
from .coverage import CoverageInputError, classify_daily_coverage
from .forecasting import ForecastInputError, forecast_product_demand
from .evidence_csv import (
    EvidenceCSVError,
    assortment_csv_template,
    calendar_csv_template,
    validate_assortment_evidence_csv,
    validate_calendar_evidence_csv,
)
from .pipeline import (
    run_and_persist_calendar_assortment_forecast,
    run_calendar_assortment_forecast,
    run_covered_product_forecast,
)
from .persistence import (
    EvaluationArtifactPersistenceError,
    persist_evaluation_artifact,
)

__all__ = [
    "CoverageInputError",
    "ForecastInputError",
    "EvidenceCSVError",
    "EvaluationArtifactError",
    "EvaluationArtifactPersistenceError",
    "assortment_csv_template",
    "calendar_csv_template",
    "build_evaluation_artifact",
    "persist_evaluation_artifact",
    "build_forecast_analytical_result",
    "classify_daily_coverage",
    "forecast_product_demand",
    "validate_assortment_evidence_csv",
    "validate_calendar_evidence_csv",
    "run_and_persist_calendar_assortment_forecast",
    "run_calendar_assortment_forecast",
    "run_covered_product_forecast",
]
