"""Tests for explicit calendar and historical assortment contracts."""
import unittest
from datetime import date, datetime

from src.pri_intelligence.calendar import (
    CalendarEvidenceError,
    build_calendar_assortment_contract,
)


def build(**overrides):
    values = {
        "start_date": "2026-01-01",
        "end_date": "2026-01-05",
        "operating_dates": [
            "2026-01-01", "2026-01-02", "2026-01-03",
            "2026-01-04", "2026-01-05",
        ],
        "calendar_source": "branch_operations_export",
        "calendar_complete": True,
        "assortment_coverage_start": "2026-01-01",
        "assortment_coverage_end": "2026-01-05",
        "active_periods": [
            {"start_date": "2026-01-02", "end_date": "2026-01-04"}
        ],
        "assortment_source": "product_lifecycle_export",
        "assortment_complete": True,
    }
    values.update(overrides)
    return build_calendar_assortment_contract(**values)


class CalendarAssortmentContractTests(unittest.TestCase):
    def test_explicit_calendar_does_not_infer_closed_days(self):
        result = build(operating_dates=["2026-01-01", "2026-01-03", "2026-01-05"])
        self.assertEqual(result["calendar"]["operating_days"], 3)
        self.assertEqual(result["calendar"]["operating_dates"], [
            "2026-01-01", "2026-01-03", "2026-01-05"
        ])

    def test_active_and_not_assorted_days_are_distinguished(self):
        result = build()
        statuses = [item["status"] for item in result["assortment"]["daily"]]
        self.assertEqual(statuses, [
            "not_assorted", "assorted", "assorted", "assorted", "not_assorted"
        ])
        self.assertTrue(result["forecast_eligible"])

    def test_unknown_assortment_history_blocks_eligibility(self):
        result = build(
            assortment_coverage_start="2026-01-02",
            assortment_coverage_end="2026-01-04",
            active_periods=[{"start_date": "2026-01-02", "end_date": "2026-01-04"}],
        )
        statuses = [item["status"] for item in result["assortment"]["daily"]]
        self.assertEqual(statuses[0], "unknown_assortment")
        self.assertEqual(statuses[-1], "unknown_assortment")
        self.assertFalse(result["forecast_eligible"])
        self.assertEqual(result["status"], "incomplete_evidence")

    def test_incomplete_calendar_blocks_eligibility(self):
        result = build(calendar_complete=False)
        self.assertFalse(result["forecast_eligible"])

    def test_incomplete_assortment_source_blocks_eligibility(self):
        result = build(assortment_complete=False)
        self.assertFalse(result["forecast_eligible"])

    def test_overlapping_assortment_periods_are_rejected(self):
        with self.assertRaises(CalendarEvidenceError):
            build(active_periods=[
                {"start_date": "2026-01-01", "end_date": "2026-01-03"},
                {"start_date": "2026-01-03", "end_date": "2026-01-05"},
            ])

    def test_duplicate_operating_dates_are_rejected(self):
        with self.assertRaises(CalendarEvidenceError):
            build(operating_dates=["2026-01-01", "2026-01-01"])

    def test_dates_outside_requested_period_are_rejected(self):
        with self.assertRaises(CalendarEvidenceError):
            build(operating_dates=["2025-12-31"])

    def test_datetime_is_not_accepted_as_daily_date(self):
        with self.assertRaises(CalendarEvidenceError):
            build(start_date=datetime(2026, 1, 1))

    def test_empty_source_label_is_rejected(self):
        with self.assertRaises(CalendarEvidenceError):
            build(calendar_source="  ")

    def test_invalid_boolean_is_rejected(self):
        with self.assertRaises(CalendarEvidenceError):
            build(calendar_complete=1)

    def test_open_ended_active_period_stops_at_evidence_coverage_end(self):
        result = build(
            assortment_coverage_end="2026-01-04",
            active_periods=[{"start_date": "2026-01-02", "end_date": None}],
        )
        self.assertEqual(
            result["assortment"]["active_periods"][0]["end_date"],
            "2026-01-04",
        )

    def test_active_periods_must_fit_declared_evidence_coverage(self):
        with self.assertRaises(CalendarEvidenceError):
            build(active_periods=[
                {"start_date": "2025-12-31", "end_date": "2026-01-04"}
            ])


if __name__ == "__main__":
    unittest.main()
