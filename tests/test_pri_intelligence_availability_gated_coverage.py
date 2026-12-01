"""Tests for the approved-availability-gated historical coverage assessment."""
import unittest
from datetime import date, timedelta

from src.pri_intelligence.availability_gated_coverage import (
    assess_approved_product_historical_coverage,
)

ORG = 10
BRANCH = 100
PRODUCT = 200


def days(count=42):
    start = date(2026, 1, 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(count)]


def sales_rows(dates):
    return [{"sale_date": day, "units_sold": float(index % 5)} for index, day in enumerate(dates)]


def availability_contract(calendar, assortment=None, *, status="availability_classified",
                          ready=True, organization_id=ORG, branch_id=BRANCH,
                          product_id=PRODUCT, daily_override=None):
    assortment = calendar if assortment is None else assortment
    daily = [
        {
            "business_date": day,
            "status": "confirmed_available" if day in assortment else "not_assorted",
        }
        for day in calendar
    ]
    if daily_override is not None:
        daily = daily_override
    return {
        "status": status,
        "availability_evidence_ready": ready,
        "forecast_eligible": False,
        "evidence_classification": "database_approved_immutable",
        "classification": {
            "status": status,
            "forecast_eligible": False,
            "scope": {
                "organization_id": organization_id,
                "branch_id": branch_id,
                "product_id": product_id,
                "timezone": "America/Panama",
            },
            "daily": daily,
        },
        "provenance": {"batch_id": 1},
    }


class AvailabilityGatedCoverageTests(unittest.TestCase):
    def assess(self, dates, contract, rows=None, assortment=None):
        assortment = dates if assortment is None else assortment
        return assess_approved_product_historical_coverage(
            sales_rows(assortment) if rows is None else rows,
            organization_id=ORG,
            branch_id=BRANCH,
            product_id=PRODUCT,
            calendar_dates=dates,
            assortment_dates=assortment,
            availability_contract=contract,
        )

    def test_complete_approved_availability_assesses_coverage_but_never_forecasts(self):
        calendar = days()
        result = self.assess(calendar, availability_contract(calendar))
        self.assertEqual(result["status"], "historical_coverage_assessed_forecast_blocked")
        self.assertEqual(result["coverage"]["status"], "ready_for_baseline")
        self.assertTrue(result["gates"]["availability_evidence_complete"])
        self.assertFalse(result["gates"]["source_authenticity_verified"])
        self.assertFalse(result["gates"]["model_evaluation_approved"])
        self.assertFalse(result["forecast_eligible"])
        self.assertIsNone(result["forecast"])

    def test_missing_availability_evidence_blocks_assessment(self):
        result = self.assess(days(), None)
        self.assertEqual(result["reason"], "missing_approved_availability_evidence")
        self.assertIsNone(result["coverage"])
        self.assertFalse(result["forecast_eligible"])

    def test_pending_or_incomplete_availability_batch_blocks_assessment(self):
        calendar = days()
        contract = availability_contract(calendar, status="incomplete_availability_evidence", ready=False)
        result = self.assess(calendar, contract)
        self.assertEqual(result["reason"], "availability_evidence_incomplete_or_untrusted")

    def test_wrong_tenant_branch_or_product_scope_blocks_assessment(self):
        calendar = days()
        for kwargs in (
            {"organization_id": ORG + 1},
            {"branch_id": BRANCH + 1},
            {"product_id": PRODUCT + 1},
        ):
            with self.subTest(kwargs=kwargs):
                result = self.assess(calendar, availability_contract(calendar, **kwargs))
                self.assertEqual(result["reason"], "availability_evidence_scope_mismatch")

    def test_point_only_unknown_day_blocks_assessment(self):
        calendar = days()
        daily = [
            {"business_date": day, "status": "confirmed_available"}
            for day in calendar
        ]
        daily[3] = {"business_date": calendar[3], "status": "unknown"}
        result = self.assess(calendar, availability_contract(calendar, daily_override=daily))
        self.assertEqual(result["reason"], "availability_not_confirmed_for_entire_assortment")

    def test_confirmed_or_possible_stockout_blocks_assessment(self):
        calendar = days()
        for status in ("confirmed_stockout", "possible_stockout"):
            daily = [
                {"business_date": day, "status": "confirmed_available"}
                for day in calendar
            ]
            daily[5]["status"] = status
            result = self.assess(calendar, availability_contract(calendar, daily_override=daily))
            self.assertEqual(result["reason"], "availability_not_confirmed_for_entire_assortment")

    def test_calendar_gap_in_availability_classification_blocks_assessment(self):
        calendar = days()
        daily = [
            {"business_date": day, "status": "confirmed_available"}
            for day in calendar[:-1]
        ]
        result = self.assess(calendar, availability_contract(calendar, daily_override=daily))
        self.assertEqual(result["reason"], "availability_does_not_cover_requested_calendar")

    def test_duplicate_daily_availability_entry_blocks_assessment(self):
        calendar = days()
        daily = [
            {"business_date": day, "status": "confirmed_available"}
            for day in calendar
        ]
        daily.append(dict(daily[0]))
        result = self.assess(calendar, availability_contract(calendar, daily_override=daily))
        self.assertEqual(result["reason"], "availability_daily_classification_invalid")

    def test_non_assorted_days_must_be_explicitly_marked(self):
        calendar = days(45)
        assortment = calendar[-42:]
        contract = availability_contract(calendar, assortment)
        result = self.assess(calendar, contract, assortment=assortment)
        self.assertTrue(result["availability_evidence_ready"])
        self.assertEqual(result["coverage"]["counts"]["not_assorted"], 3)
        self.assertFalse(result["forecast_eligible"])

    def test_missing_sales_observation_keeps_coverage_incomplete(self):
        calendar = days(43)
        rows = sales_rows(calendar[:-1])
        result = self.assess(calendar, availability_contract(calendar), rows=rows)
        self.assertEqual(result["coverage"]["status"], "incomplete_coverage")
        self.assertEqual(result["reason"], "incomplete_coverage")
        self.assertFalse(result["forecast_eligible"])


if __name__ == "__main__":
    unittest.main()
