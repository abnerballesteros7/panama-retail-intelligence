"""Tests for the coverage-gated PRI Intelligence forecast pipeline."""
import unittest
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

from src.pri_intelligence.pipeline import (
    run_and_persist_calendar_assortment_forecast,
    run_covered_product_forecast,
)


def calendar(days=42):
    start = date(2026, 1, 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(days)]


def observations(days):
    return [{"sale_date": day, "units_sold": float(index % 6)} for index, day in enumerate(days)]


class CoveredForecastPipelineTests(unittest.TestCase):
    def test_complete_coverage_runs_forecast(self):
        days = calendar(42)
        result = run_covered_product_forecast(
            observations(days), branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=days, horizon_days=14,
        )
        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["coverage"]["status"], "ready_for_baseline")
        self.assertEqual(len(result["forecast"]["forecast"]), 14)
        self.assertEqual(result["forecast"]["branch_id"], 12)
        self.assertEqual(result["forecast"]["product_id"], 99)

    def test_missing_observation_blocks_forecast(self):
        days = calendar(43)
        rows = observations(days[:-1])
        result = run_covered_product_forecast(
            rows, branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=days,
        )
        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(result["reason"], "incomplete_coverage")
        self.assertIsNone(result["forecast"])

    def test_stockout_blocks_forecast_even_with_42_usable_days(self):
        days = calendar(43)
        result = run_covered_product_forecast(
            observations(days), branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=days,
            stockout_dates=[days[0]],
        )
        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(result["reason"], "incomplete_coverage")

    def test_non_contiguous_assortment_blocks_forecast(self):
        days = calendar(43)
        assortment = [day for index, day in enumerate(days) if index != 20]
        rows = observations(assortment)
        result = run_covered_product_forecast(
            rows, branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=assortment,
        )
        self.assertEqual(result["coverage"]["status"], "ready_for_baseline")
        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(result["reason"], "non_contiguous_assortment_or_calendar")

    def test_pre_assortment_days_do_not_break_contiguous_history(self):
        days = calendar(45)
        active = days[-42:]
        result = run_covered_product_forecast(
            observations(active), branch_id=12, product_id=99,
            calendar_dates=days, assortment_dates=active,
        )
        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["coverage"]["counts"]["not_assorted"], 3)


    def test_complete_calendar_assortment_contract_drives_forecast(self):
        from src.pri_intelligence.calendar import build_calendar_assortment_contract
        from src.pri_intelligence.pipeline import run_calendar_assortment_forecast

        days = calendar(45)
        contract = build_calendar_assortment_contract(
            start_date=days[0],
            end_date=days[-1],
            operating_dates=days,
            calendar_source="verified_branch_calendar_export",
            calendar_complete=True,
            assortment_coverage_start=days[0],
            assortment_coverage_end=days[-1],
            active_periods=[{"start_date": days[-42], "end_date": days[-1]}],
            assortment_source="verified_product_lifecycle_export",
            assortment_complete=True,
        )
        result = run_calendar_assortment_forecast(
            observations(days[-42:]),
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=contract,
            horizon_days=7,
        )
        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["coverage"]["counts"]["not_assorted"], 3)
        self.assertEqual(len(result["forecast"]["forecast"]), 7)

    def test_database_approved_operational_evidence_reaches_sales_coverage_gate(self):
        from src.pri_intelligence.pipeline import run_calendar_assortment_forecast

        days = calendar(45)
        contract = {
            "status": "complete",
            "forecast_eligible": False,
            "operational_evidence_ready": True,
            "evidence_classification": "database_approved_immutable",
            "forecast_block_reason": "sales_coverage_not_evaluated",
            "calendar": {"operating_dates": days},
            "assortment": {
                "daily": [
                    {
                        "date": day,
                        "status": "assorted" if day in days[-42:] else "not_assorted",
                    }
                    for day in days
                ]
            },
            "warnings": [
                "La fuente externa no ha sido autenticada."
            ],
        }
        result = run_calendar_assortment_forecast(
            observations(days[-42:]),
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=contract,
        )

        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["coverage"]["status"], "ready_for_baseline")
        self.assertFalse(result["calendar_assortment"]["forecast_eligible"])
        self.assertEqual(
            result["calendar_assortment"]["evidence_classification"],
            "database_approved_immutable",
        )

    def test_database_approved_classification_without_readiness_fails_closed(self):
        from src.pri_intelligence.pipeline import run_calendar_assortment_forecast

        days = calendar(45)
        contract = {
            "status": "complete",
            "forecast_eligible": False,
            "operational_evidence_ready": False,
            "evidence_classification": "database_approved_immutable",
            "forecast_block_reason": "sales_coverage_not_evaluated",
            "calendar": {"operating_dates": days},
            "assortment": {
                "daily": [
                    {"date": day, "status": "assorted"}
                    for day in days
                ]
            },
        }
        result = run_calendar_assortment_forecast(
            observations(days),
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=contract,
        )

        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(
            result["reason"],
            "incomplete_calendar_or_assortment_evidence",
        )
        self.assertIsNone(result["forecast"])

    def test_unknown_assortment_history_blocks_forecast(self):
        from src.pri_intelligence.calendar import build_calendar_assortment_contract
        from src.pri_intelligence.pipeline import run_calendar_assortment_forecast

        days = calendar(45)
        contract = build_calendar_assortment_contract(
            start_date=days[0],
            end_date=days[-1],
            operating_dates=days,
            calendar_source="branch_calendar_export",
            calendar_complete=True,
            assortment_coverage_start=days[1],
            assortment_coverage_end=days[-1],
            active_periods=[{"start_date": days[1], "end_date": days[-1]}],
            assortment_source="partial_product_export",
            assortment_complete=False,
        )
        result = run_calendar_assortment_forecast(
            observations(days[1:]),
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=contract,
        )
        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(
            result["reason"], "incomplete_calendar_or_assortment_evidence"
        )
        self.assertIsNone(result["forecast"])

    def test_contract_date_mismatch_is_rejected(self):
        from src.pri_intelligence.pipeline import run_calendar_assortment_forecast

        contract = {
            "status": "complete",
            "forecast_eligible": True,
            "evidence_classification": "caller_supplied_not_verified",
            "calendar": {"operating_dates": ["2026-01-01"]},
            "assortment": {"daily": []},
        }
        with self.assertRaises(ValueError):
            run_calendar_assortment_forecast(
                [], branch_id=12, product_id=99,
                calendar_assortment_contract=contract,
            )

    def test_invalid_minimum_cannot_bypass_forecast_requirements(self):
        days = calendar(42)
        with self.assertRaises(ValueError):
            run_covered_product_forecast(
                observations(days), branch_id=12, product_id=99,
                calendar_dates=days, assortment_dates=days,
                minimum_observations=10,
            )



class PersistedForecastPipelineTests(unittest.TestCase):
    def setUp(self):
        self.days = calendar(45)
        self.active_days = self.days[-42:]
        self.rows = observations(self.active_days)
        self.contract = {
            "status": "complete",
            "forecast_eligible": True,
            "evidence_classification": "caller_supplied_not_verified",
            "calendar": {"operating_dates": self.days},
            "assortment": {
                "daily": [
                    {
                        "date": day,
                        "status": "assorted" if day in self.active_days else "not_assorted",
                    }
                    for day in self.days
                ]
            },
        }
        self.supabase = Mock()
        self.supabase.rpc.return_value.execute.return_value = SimpleNamespace(
            data=456
        )

    def test_eligible_unverified_forecast_is_not_persisted_by_default(self):
        result = run_and_persist_calendar_assortment_forecast(
            self.supabase,
            self.rows,
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=self.contract,
        )

        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["evaluation_artifact"]["status"], "skipped")
        self.assertEqual(
            result["evaluation_artifact"]["reason"],
            "experimental_persistence_requires_opt_in",
        )
        self.supabase.rpc.assert_not_called()

    def test_eligible_forecast_is_persisted_through_authenticated_rpc_with_explicit_opt_in(self):
        result = run_and_persist_calendar_assortment_forecast(
            self.supabase,
            self.rows,
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=self.contract,
            allow_experimental_persistence=True,
        )

        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["evaluation_artifact"]["status"], "persisted")
        self.assertEqual(result["evaluation_artifact"]["id"], 456)
        self.supabase.rpc.assert_called_once()
        name, params = self.supabase.rpc.call_args.args
        self.assertEqual(name, "persist_intelligence_evaluation_artifact")
        self.assertEqual(params["p_supermarket_id"], 12)
        self.assertEqual(params["p_product_id"], 99)

    def test_database_approved_evidence_is_not_persisted_by_default(self):
        approved_contract = {
            "status": "complete",
            "forecast_eligible": False,
            "operational_evidence_ready": True,
            "evidence_classification": "database_approved_immutable",
            "forecast_block_reason": "sales_coverage_not_evaluated",
            "calendar": {"operating_dates": self.days},
            "assortment": {
                "daily": [
                    {
                        "date": day,
                        "status": "assorted" if day in self.active_days else "not_assorted",
                    }
                    for day in self.days
                ]
            },
        }
        result = run_and_persist_calendar_assortment_forecast(
            self.supabase,
            self.rows,
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=approved_contract,
        )

        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["evaluation_artifact"]["status"], "skipped")
        self.assertEqual(
            result["evaluation_artifact"]["reason"],
            "experimental_persistence_requires_opt_in",
        )
        self.supabase.rpc.assert_not_called()

    def test_database_approved_evidence_persists_with_explicit_opt_in(self):
        approved_contract = {
            "status": "complete",
            "forecast_eligible": False,
            "operational_evidence_ready": True,
            "evidence_classification": "database_approved_immutable",
            "forecast_block_reason": "sales_coverage_not_evaluated",
            "calendar": {"operating_dates": self.days},
            "assortment": {
                "daily": [
                    {
                        "date": day,
                        "status": "assorted" if day in self.active_days else "not_assorted",
                    }
                    for day in self.days
                ]
            },
        }
        result = run_and_persist_calendar_assortment_forecast(
            self.supabase,
            self.rows,
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=approved_contract,
            allow_experimental_persistence=True,
        )

        self.assertEqual(result["status"], "experimental_forecast")
        self.assertEqual(result["evaluation_artifact"]["status"], "persisted")
        self.supabase.rpc.assert_called_once()

    def test_experimental_persistence_opt_in_must_be_a_boolean(self):
        with self.assertRaises(ValueError):
            run_and_persist_calendar_assortment_forecast(
                self.supabase,
                self.rows,
                branch_id=12,
                product_id=99,
                calendar_assortment_contract=self.contract,
                allow_experimental_persistence="true",
            )
        self.supabase.rpc.assert_not_called()

    def test_ineligible_forecast_never_attempts_database_write(self):
        result = run_and_persist_calendar_assortment_forecast(
            self.supabase,
            self.rows,
            branch_id=12,
            product_id=99,
            calendar_assortment_contract={
                "status": "incomplete",
                "forecast_eligible": False,
            },
        )

        self.assertEqual(result["status"], "not_forecastable")
        self.assertEqual(result["evaluation_artifact"]["status"], "skipped")
        self.assertEqual(
            result["evaluation_artifact"]["reason"],
            "forecast_not_eligible",
        )
        self.supabase.rpc.assert_not_called()

    def test_explicit_provenance_is_forwarded_without_inference(self):
        run_and_persist_calendar_assortment_forecast(
            self.supabase,
            self.rows,
            branch_id=12,
            product_id=99,
            calendar_assortment_contract=self.contract,
            allow_experimental_persistence=True,
            source_revision="a" * 40,
            runtime_python="3.14.10",
        )

        params = self.supabase.rpc.call_args.args[1]
        self.assertEqual(
            params["p_artifact"]["execution_provenance"]["source_revision"],
            "a" * 40,
        )
        self.assertEqual(
            params["p_artifact"]["execution_provenance"]["runtime_python"],
            "3.14.10",
        )
        self.assertEqual(
            params["p_artifact"]["execution_provenance"]["dependency_lock_sha256"],
            "unknown",
        )


if __name__ == "__main__":
    unittest.main()