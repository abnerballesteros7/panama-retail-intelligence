"""Tests for strict operational evidence CSV validation."""
import unittest

from src.pri_intelligence.evidence_csv import (
    EvidenceCSVError,
    assortment_csv_template,
    calendar_csv_template,
    validate_assortment_evidence_csv,
    validate_calendar_evidence_csv,
)


class CalendarEvidenceCSVTests(unittest.TestCase):
    def setUp(self):
        self.csv = (
            "business_date,day_status,source_reference\n"
            "2026-01-01,expected_reporting_day,POS close 001\n"
            "2026-01-02,confirmed_closed,closure log 002\n"
            "2026-01-03,expected_reporting_day,POS close 003\n"
        )

    def test_valid_calendar_requires_explicit_open_and_closed_dates(self):
        result = validate_calendar_evidence_csv(
            self.csv, period_start="2026-01-01", period_end="2026-01-03"
        )
        self.assertTrue(result["complete"])
        self.assertEqual(result["counts"], {
            "expected_reporting_day": 2, "confirmed_closed": 1
        })
        self.assertEqual(result["trust"], "unverified_pending_authorized_review")
        self.assertEqual(result["days"][0]["source_row_number"], 2)

    def test_missing_calendar_date_is_rejected(self):
        with self.assertRaisesRegex(EvidenceCSVError, "Calendario incompleto"):
            validate_calendar_evidence_csv(
                self.csv.splitlines()[0] + "\n" + self.csv.splitlines()[1] + "\n",
                period_start="2026-01-01", period_end="2026-01-03",
            )

    def test_duplicate_date_is_rejected(self):
        duplicate = self.csv + "2026-01-03,confirmed_closed,other source\n"
        with self.assertRaisesRegex(EvidenceCSVError, "Fecha duplicada"):
            validate_calendar_evidence_csv(
                duplicate, period_start="2026-01-01", period_end="2026-01-03"
            )

    def test_date_outside_period_is_rejected(self):
        outside = self.csv + "2026-01-04,confirmed_closed,source\n"
        with self.assertRaisesRegex(EvidenceCSVError, "fuera del período"):
            validate_calendar_evidence_csv(
                outside, period_start="2026-01-01", period_end="2026-01-03"
            )

    def test_invalid_day_status_is_rejected(self):
        invalid = self.csv.replace("confirmed_closed", "closed")
        with self.assertRaisesRegex(EvidenceCSVError, "Estado inválido"):
            validate_calendar_evidence_csv(
                invalid, period_start="2026-01-01", period_end="2026-01-03"
            )

    def test_uploaded_complete_flag_is_not_an_accepted_column(self):
        with self.assertRaisesRegex(EvidenceCSVError, "Encabezados inválidos"):
            validate_calendar_evidence_csv(
                "business_date,day_status,source_reference,complete\n"
                "2026-01-01,expected_reporting_day,pos,true\n",
                period_start="2026-01-01", period_end="2026-01-01",
            )

    def test_excessive_calendar_period_is_rejected(self):
        with self.assertRaisesRegex(EvidenceCSVError, "100 años"):
            validate_calendar_evidence_csv(
                self.csv, period_start="1900-01-01", period_end="2026-01-03"
            )

    def test_datetime_period_boundary_is_rejected(self):
        from datetime import datetime
        with self.assertRaisesRegex(EvidenceCSVError, "sin hora"):
            validate_calendar_evidence_csv(
                self.csv, period_start=datetime(2026, 1, 1), period_end="2026-01-03"
            )

    def test_template_has_only_expected_headers(self):
        self.assertEqual(
            calendar_csv_template(),
            "business_date,day_status,source_reference\n",
        )


class AssortmentEvidenceCSVTests(unittest.TestCase):
    def setUp(self):
        self.csv = (
            "sku,status,effective_from,effective_to,source_reference\n"
            "SKU-1,not_assorted,2026-01-01,2026-01-01,ERP export v4\n"
            "SKU-1,assorted,2026-01-02,2026-01-03,ERP export v4\n"
            "SKU-2,assorted,2026-01-01,2026-01-03,ERP export v4\n"
        )

    def validate(self, content=None, expected_skus=("SKU-1", "SKU-2")):
        return validate_assortment_evidence_csv(
            self.csv if content is None else content,
            coverage_start="2026-01-01",
            coverage_end="2026-01-03",
            expected_skus=expected_skus,
        )

    def test_valid_assortment_covers_every_authorized_sku(self):
        result = self.validate()
        self.assertTrue(result["complete"])
        self.assertEqual(result["sku_count"], 2)
        self.assertEqual(len(result["intervals"]), 3)
        self.assertEqual(result["trust"], "unverified_pending_authorized_review")

    def test_missing_sku_history_is_rejected(self):
        with self.assertRaisesRegex(EvidenceCSVError, "Falta el historial"):
            self.validate(expected_skus=("SKU-1", "SKU-2", "SKU-3"))

    def test_unknown_sku_is_rejected(self):
        invalid = self.csv + "SKU-3,assorted,2026-01-01,2026-01-03,ERP\n"
        with self.assertRaisesRegex(EvidenceCSVError, "no autorizado"):
            self.validate(invalid)

    def test_gap_in_sku_history_is_rejected(self):
        gap = self.csv.replace(
            "SKU-1,assorted,2026-01-02,2026-01-03,ERP export v4\n", ""
        ).replace(
            "SKU-1,not_assorted,2026-01-01,2026-01-01,ERP export v4\n",
            "SKU-1,not_assorted,2026-01-01,2026-01-01,ERP export v4\n"
            "SKU-1,assorted,2026-01-03,2026-01-03,ERP export v4\n",
        )
        with self.assertRaisesRegex(EvidenceCSVError, "vacío"):
            self.validate(gap)

    def test_overlapping_intervals_are_rejected(self):
        overlap = self.csv + "SKU-1,not_assorted,2026-01-03,2026-01-03,manual correction\n"
        with self.assertRaisesRegex(EvidenceCSVError, "solapados"):
            self.validate(overlap)

    def test_incomplete_end_coverage_is_rejected(self):
        incomplete = self.csv.replace(
            "SKU-2,assorted,2026-01-01,2026-01-03,ERP export v4\n",
            "SKU-2,assorted,2026-01-01,2026-01-02,ERP export v4\n",
        )
        with self.assertRaisesRegex(EvidenceCSVError, "no cubre"):
            self.validate(incomplete)

    def test_invalid_status_is_rejected(self):
        invalid = self.csv.replace("not_assorted", "unknown")
        with self.assertRaisesRegex(EvidenceCSVError, "Estado inválido"):
            self.validate(invalid)

    def test_case_insensitive_duplicate_catalog_skus_are_rejected(self):
        with self.assertRaisesRegex(EvidenceCSVError, "SKU duplicados"):
            self.validate(expected_skus=("SKU-1", "sku-1"))

    def test_template_has_only_expected_headers(self):
        self.assertEqual(
            assortment_csv_template(),
            "sku,status,effective_from,effective_to,source_reference\n",
        )


if __name__ == "__main__":
    unittest.main()
