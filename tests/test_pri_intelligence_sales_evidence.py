"""Tests for the authenticated daily_sales coverage evidence adapter."""
import unittest
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from src.pri_intelligence.sales_evidence import load_daily_sales_coverage_evidence


START = "2026-12-01"
END = "2026-12-03"
BRANCH = 10
PRODUCT = 20


def principal():
    return {
        "is_super_admin": False,
        "branches": [{"id": BRANCH, "organization_id": 1, "is_active": True}],
        "permissions_by_branch": {str(BRANCH): ["sales.read"]},
    }


def operational_contract():
    dates = ["2026-12-01", "2026-12-02", "2026-12-03"]
    return {
        "operational_evidence_ready": True,
        "forecast_eligible": False,
        "provenance": {
            "branch_id": BRANCH,
            "product_id": PRODUCT,
            "calendar": {"batch_id": 101},
            "assortment": {"batch_id": 102},
        },
        "calendar": {"operating_dates": dates},
        "assortment": {
            "daily": [
                {"date": day, "status": "assorted"} for day in dates
            ]
        },
    }


class FakeQuery:
    def __init__(self, client):
        self.client = client
        self.filters = {}
        self.lower = {}
        self.upper = {}
        self.offset = 0
        self.limit = 1000

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters[key] = value
        return self

    def gte(self, key, value):
        self.lower[key] = value
        return self

    def lte(self, key, value):
        self.upper[key] = value
        return self

    def order(self, *_args, **_kwargs):
        return self

    def range(self, start, end):
        self.offset = start
        self.limit = end - start + 1
        return self

    def execute(self):
        self.client.last_query = self
        rows = list(self.client.rows)
        for key, value in self.filters.items():
            rows = [row for row in rows if row.get(key) == value]
        for key, value in self.lower.items():
            rows = [row for row in rows if row.get(key) >= value]
        for key, value in self.upper.items():
            rows = [row for row in rows if row.get(key) <= value]
        return SimpleNamespace(data=rows[self.offset:self.offset + self.limit])


class FakeSupabase:
    def __init__(self, rows):
        self.rows = rows
        self.last_query = None

    def table(self, table_name):
        if table_name != "daily_sales":
            raise AssertionError(f"Unexpected table: {table_name}")
        return FakeQuery(self)


def sales_row(day, units, revenue=0):
    return {
        "supermarket_id": BRANCH,
        "product_id": PRODUCT,
        "sale_date": day,
        "quantity_sold": units,
        "total_amount": revenue,
        "source": "csv",
    }


class DailySalesEvidenceTests(unittest.TestCase):
    @patch(
        "src.pri_intelligence.sales_evidence.load_approved_operational_evidence_contract",
        return_value=operational_contract(),
    )
    def test_distinguishes_explicit_zero_from_missing_day(self, _loader):
        client = FakeSupabase([
            sales_row("2026-12-01", 0, 0),
            sales_row("2026-12-02", 4, 12.50),
        ])
        result = load_daily_sales_coverage_evidence(
            client, principal(), branch_id=BRANCH, product_id=PRODUCT,
            start_date=START, end_date=END,
        )
        self.assertEqual(result["status"], "sales_coverage_observed")
        self.assertTrue(result["sales_evidence_ready"])
        self.assertFalse(result["forecast_eligible"])
        self.assertEqual(result["counts"]["explicit_zero_days"], 1)
        self.assertEqual(result["counts"]["missing_observation_days"], 1)
        self.assertEqual(result["coverage"]["status"], "insufficient_history")
        self.assertEqual(client.last_query.filters, {
            "supermarket_id": BRANCH,
            "product_id": PRODUCT,
        })

    @patch(
        "src.pri_intelligence.sales_evidence.load_approved_operational_evidence_contract",
        return_value=operational_contract(),
    )
    def test_never_enables_forecast_even_when_all_dates_have_rows(self, _loader):
        client = FakeSupabase([
            sales_row("2026-12-01", 1, 2),
            sales_row("2026-12-02", 2, 4),
            sales_row("2026-12-03", 3, 6),
        ])
        result = load_daily_sales_coverage_evidence(
            client, principal(), branch_id=BRANCH, product_id=PRODUCT,
            start_date=START, end_date=END,
        )
        self.assertTrue(result["structural_coverage_complete"] is False)
        self.assertFalse(result["forecast_eligible"])
        self.assertIn("stockout_history_not_evaluated", result["forecast_block_reasons"])
        self.assertIn(
            "daily_sales_source_completeness_not_attested",
            result["forecast_block_reasons"],
        )

    def test_denies_without_sales_read_permission_before_database_access(self):
        class NeverUsed:
            def table(self, _name):
                raise AssertionError("Database access must not occur.")

        user = principal()
        user["permissions_by_branch"] = {str(BRANCH): []}
        result = load_daily_sales_coverage_evidence(
            NeverUsed(), user, branch_id=BRANCH, product_id=PRODUCT,
            start_date=START, end_date=END,
        )
        self.assertFalse(result["sales_evidence_ready"])
        self.assertFalse(result["forecast_eligible"])
        self.assertIn("sales.read", result["reason"])

    @patch(
        "src.pri_intelligence.sales_evidence.load_approved_operational_evidence_contract",
        return_value={"operational_evidence_ready": False, "reason": "pending_review"},
    )
    def test_does_not_query_sales_without_approved_operational_evidence(self, _loader):
        class NeverUsed:
            def table(self, _name):
                raise AssertionError("Sales must not be queried.")

        result = load_daily_sales_coverage_evidence(
            NeverUsed(), principal(), branch_id=BRANCH, product_id=PRODUCT,
            start_date=START, end_date=END,
        )
        self.assertFalse(result["sales_evidence_ready"])
        self.assertEqual(result["reason"], "pending_review")

    @patch(
        "src.pri_intelligence.sales_evidence.load_approved_operational_evidence_contract",
        return_value=operational_contract(),
    )
    def test_rejects_rows_outside_branch_scope(self, _loader):
        client = FakeSupabase([{
            **sales_row("2026-12-01", 1, 2),
            "supermarket_id": 999,
        }])
        result = load_daily_sales_coverage_evidence(
            client, principal(), branch_id=BRANCH, product_id=PRODUCT,
            start_date=START, end_date=END,
        )
        self.assertFalse(result["sales_evidence_ready"])
        self.assertFalse(result["forecast_eligible"])

    def test_rejects_period_over_366_days(self):
        class NeverUsed:
            def table(self, _name):
                raise AssertionError("Database access must not occur.")

        result = load_daily_sales_coverage_evidence(
            NeverUsed(), principal(), branch_id=BRANCH, product_id=PRODUCT,
            start_date="2025-01-01", end_date="2026-01-02",
        )
        self.assertFalse(result["sales_evidence_ready"])
        self.assertIn("366", result["reason"])


if __name__ == "__main__":
    unittest.main()
