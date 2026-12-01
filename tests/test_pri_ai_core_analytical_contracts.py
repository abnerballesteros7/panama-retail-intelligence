"""Tests for provider-neutral analytical result contracts."""
import unittest

from src.pri_ai_core.contracts import (
    AnalyticalModel,
    AnalyticalPeriod,
    AnalyticalResult,
    AnalyticalResultError,
    AnalyticalScope,
    DataProvenance,
)


class AnalyticalContractTests(unittest.TestCase):
    def build_result(self, **overrides):
        values = {
            "capability": "forecast_product_demand",
            "status": "experimental",
            "scope": AnalyticalScope(
                scope_type="branch",
                organization_id=4,
                branch_id=12,
                product_id=99,
            ),
            "period": AnalyticalPeriod(
                start_date="2026-12-02",
                end_date="2026-12-08",
                observation_count=7,
            ),
            "unit": "units",
            "model": AnalyticalModel(
                name="seasonal_naive_7",
                version="baseline-v1",
                evaluation_method="rolling_origin_with_final_holdout",
                evaluation_metrics={"mae": 1.25, "wape": 0.18},
            ),
            "provenance": DataProvenance(
                source="synthetic_fixture",
                classification="synthetic",
            ),
            "payload": {"forecast": [{"date": "2026-12-02", "units": 3.5}]},
            "warnings": ["Prototipo experimental; no validado comercialmente."],
        }
        values.update(overrides)
        return AnalyticalResult(**values)

    def test_result_serializes_to_json_compatible_structure(self):
        result = self.build_result()
        exported = result.to_dict()
        self.assertEqual(exported["scope"]["branch_id"], 12)
        self.assertEqual(exported["unit"], "units")
        self.assertEqual(exported["payload"]["forecast"][0]["units"], 3.5)
        self.assertEqual(exported["provenance"]["classification"], "synthetic")

    def test_payload_is_defensively_copied_and_immutable(self):
        payload = {"forecast": [{"units": 2}]}
        result = self.build_result(payload=payload)
        payload["forecast"][0]["units"] = 999
        self.assertEqual(result.to_dict()["payload"]["forecast"][0]["units"], 2)
        with self.assertRaises(TypeError):
            result.payload["new_key"] = "not allowed"

    def test_invalid_period_order_is_rejected(self):
        with self.assertRaises(AnalyticalResultError):
            AnalyticalPeriod("2026-12-09", "2026-12-08", 2)

    def test_invalid_date_format_is_rejected(self):
        with self.assertRaises(AnalyticalResultError):
            AnalyticalPeriod("01-12-2026", "2026-12-08", 2)

    def test_branch_scope_requires_organization_and_branch(self):
        with self.assertRaises(AnalyticalResultError):
            AnalyticalScope(scope_type="branch", branch_id=12)

    def test_global_scope_cannot_contain_tenant_identifiers(self):
        with self.assertRaises(AnalyticalResultError):
            AnalyticalScope(
                scope_type="global",
                organization_id=4,
                branch_id=12,
            )

    def test_authorized_data_requires_authorization_reference(self):
        with self.assertRaises(AnalyticalResultError):
            DataProvenance(
                source="tenant_daily_sales",
                classification="tenant_authorized",
            )

    def test_non_finite_metric_is_rejected(self):
        with self.assertRaises(AnalyticalResultError):
            AnalyticalModel(
                name="baseline",
                version="v1",
                evaluation_metrics={"mae": float("nan")},
            )

    def test_payload_rejects_non_json_values(self):
        with self.assertRaises(AnalyticalResultError):
            self.build_result(payload={"object": object()})

    def test_invalid_status_is_rejected(self):
        with self.assertRaises(AnalyticalResultError):
            self.build_result(status="production_accurate")


if __name__ == "__main__":
    unittest.main()
