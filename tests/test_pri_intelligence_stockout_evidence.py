"""Tests for conservative historical stockout evidence classification."""
import unittest
from datetime import date, timedelta

from src.pri_intelligence.stockout_evidence import (
    StockoutEvidenceError,
    classify_stockout_evidence,
)


ORG, BRANCH, PRODUCT = 7, 12, 99
DIGEST = "a" * 64
DAY = date(2026, 11, 1)


def event(event_id, *, kind="interval", status="confirmed_stockout", **times):
    base = {
        "event_id": event_id,
        "organization_id": ORG,
        "branch_id": BRANCH,
        "product_id": PRODUCT,
        "approval_status": "approved",
        "submitted_by": "uploader",
        "reviewed_by": "reviewer",
        "source_category": "erp_availability_export",
        "source_reference": "ERP batch 2026-11",
        "content_sha256": DIGEST,
        "observation_kind": kind,
        "status": status,
    }
    base.update(times)
    return base


def classify(events, days=1, assortment=None):
    calendar = [(DAY + timedelta(days=i)).isoformat() for i in range(days)]
    return classify_stockout_evidence(
        events,
        organization_id=ORG,
        branch_id=BRANCH,
        product_id=PRODUCT,
        calendar_dates=calendar,
        assortment_dates=assortment if assortment is not None else calendar,
    )


class StockoutEvidenceTests(unittest.TestCase):
    def test_confirmed_interval_censors_intersecting_day(self):
        result = classify([event(
            "s1", starts_at="2026-11-01T10:00:00-05:00",
            ends_at="2026-11-01T11:00:00-05:00",
        )])
        self.assertEqual(result["daily"][0]["status"], "confirmed_stockout")
        self.assertEqual(result["confirmed_stockout_dates"], ["2026-11-01"])
        self.assertFalse(result["forecast_eligible"])

    def test_possible_interval_is_not_promoted_to_confirmed(self):
        result = classify([event(
            "s1", status="possible_stockout",
            starts_at="2026-11-01T10:00:00-05:00",
            ends_at="2026-11-01T11:00:00-05:00",
        )])
        self.assertEqual(result["daily"][0]["status"], "possible_stockout")

    def test_point_stockout_does_not_infer_duration(self):
        result = classify([event(
            "s1", kind="point", status="confirmed_stockout",
            observed_at="2026-11-01T10:00:00-05:00",
        )])
        self.assertEqual(result["daily"][0]["status"], "possible_stockout")
        self.assertEqual(result["counts"]["confirmed_stockout"], 0)

    def test_single_available_point_does_not_confirm_full_day(self):
        result = classify([event(
            "a1", kind="point", status="confirmed_available",
            observed_at="2026-11-01T10:00:00-05:00",
        )])
        self.assertEqual(result["daily"][0]["status"], "unknown")

    def test_full_day_available_interval_confirms_day(self):
        result = classify([event(
            "a1", status="confirmed_available",
            starts_at="2026-11-01T00:00:00-05:00",
            ends_at="2026-11-02T00:00:00-05:00",
        )])
        self.assertEqual(result["daily"][0]["status"], "confirmed_available")

    def test_adjacent_available_intervals_can_cover_full_day(self):
        result = classify([
            event("a1", status="confirmed_available",
                  starts_at="2026-11-01T00:00:00-05:00",
                  ends_at="2026-11-01T12:00:00-05:00"),
            event("a2", status="confirmed_available",
                  starts_at="2026-11-01T12:00:00-05:00",
                  ends_at="2026-11-02T00:00:00-05:00"),
        ])
        self.assertEqual(result["daily"][0]["status"], "confirmed_available")

    def test_gap_in_available_intervals_remains_unknown(self):
        result = classify([
            event("a1", status="confirmed_available",
                  starts_at="2026-11-01T00:00:00-05:00",
                  ends_at="2026-11-01T11:00:00-05:00"),
            event("a2", status="confirmed_available",
                  starts_at="2026-11-01T12:00:00-05:00",
                  ends_at="2026-11-02T00:00:00-05:00"),
        ])
        self.assertEqual(result["daily"][0]["status"], "unknown")

    def test_stockout_overrides_available_interval(self):
        result = classify([
            event("a1", status="confirmed_available",
                  starts_at="2026-11-01T00:00:00-05:00",
                  ends_at="2026-11-02T00:00:00-05:00"),
            event("s1", starts_at="2026-11-01T10:00:00-05:00",
                  ends_at="2026-11-01T11:00:00-05:00"),
        ])
        self.assertEqual(result["daily"][0]["status"], "confirmed_stockout")

    def test_timezone_is_normalized_to_panama_business_day(self):
        result = classify([event(
            "s1", kind="point", status="possible_stockout",
            observed_at="2026-11-02T04:30:00Z",
        )], days=2)
        self.assertEqual(result["daily"][0]["status"], "possible_stockout")
        self.assertEqual(result["daily"][1]["status"], "unknown")

    def test_interval_end_is_exclusive(self):
        result = classify([event(
            "s1", starts_at="2026-10-31T23:00:00-05:00",
            ends_at="2026-11-01T00:00:00-05:00",
        )], days=2)
        self.assertEqual(result["daily"][0]["status"], "unknown")
        self.assertEqual(result["daily"][1]["status"], "unknown")

    def test_not_assorted_is_separate_from_unknown(self):
        result = classify([], days=1, assortment=[])
        self.assertEqual(result["daily"][0]["status"], "not_assorted")
        self.assertEqual(result["counts"]["unknown"], 0)

    def test_unapproved_evidence_is_rejected(self):
        item = event("s1", starts_at="2026-11-01T00:00:00-05:00",
                     ends_at="2026-11-02T00:00:00-05:00")
        item["approval_status"] = "pending"
        with self.assertRaises(StockoutEvidenceError):
            classify([item])

    def test_self_review_is_rejected(self):
        item = event("s1", starts_at="2026-11-01T00:00:00-05:00",
                     ends_at="2026-11-02T00:00:00-05:00")
        item["reviewed_by"] = item["submitted_by"]
        with self.assertRaises(StockoutEvidenceError):
            classify([item])

    def test_cross_tenant_branch_or_product_evidence_is_rejected(self):
        for field, value in (("organization_id", 8), ("branch_id", 13), ("product_id", 100)):
            item = event("s1", starts_at="2026-11-01T00:00:00-05:00",
                         ends_at="2026-11-02T00:00:00-05:00")
            item[field] = value
            with self.subTest(field=field), self.assertRaises(StockoutEvidenceError):
                classify([item])

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaises(StockoutEvidenceError):
            classify([event("s1", starts_at="2026-11-01T00:00:00",
                            ends_at="2026-11-02T00:00:00-05:00")])

    def test_inverted_interval_is_rejected(self):
        with self.assertRaises(StockoutEvidenceError):
            classify([event("s1", starts_at="2026-11-02T00:00:00-05:00",
                            ends_at="2026-11-01T00:00:00-05:00")])

    def test_duplicate_event_ids_are_rejected(self):
        item = event("s1", starts_at="2026-11-01T00:00:00-05:00",
                     ends_at="2026-11-02T00:00:00-05:00")
        with self.assertRaises(StockoutEvidenceError):
            classify([item, item])

    def test_bad_digest_is_rejected(self):
        item = event("s1", starts_at="2026-11-01T00:00:00-05:00",
                     ends_at="2026-11-02T00:00:00-05:00")
        item["content_sha256"] = "not-a-digest"
        with self.assertRaises(StockoutEvidenceError):
            classify([item])


if __name__ == "__main__":
    unittest.main()
