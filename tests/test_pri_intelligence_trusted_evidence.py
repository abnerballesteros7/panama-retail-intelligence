"""Tests for the approved immutable operational evidence adapter."""
import unittest
from types import SimpleNamespace

from src.pri_intelligence.trusted_evidence import (
    TrustedOperationalEvidenceError,
    build_approved_operational_evidence_contract,
    load_approved_operational_evidence_contract,
)


START = "2026-12-01"
END = "2026-12-03"
BRANCH_ID = 100
PRODUCT_ID = 200
CALENDAR_DIGEST = "a" * 64
ASSORTMENT_DIGEST = "b" * 64


def batch(kind, batch_id, digest, source_category):
    return {
        "id": batch_id,
        "organization_id": 10,
        "supermarket_id": BRANCH_ID,
        "evidence_kind": kind,
        "source_category": source_category,
        "source_reference": "authorized export",
        "original_filename": "evidence.csv",
        "content_sha256": digest,
        "byte_size": 128,
        "coverage_start": START,
        "coverage_end": END,
        "validator_version": "pri-evidence-submission-v1",
        "validation_status": "passed",
        "status": "approved",
        "submitted_by": "manager-user",
        "submitted_at": "2026-12-01T10:00:00Z",
        "reviewed_by": "owner-user",
        "reviewed_at": "2026-12-01T11:00:00Z",
        "review_reason": "Compared with branch records",
        "supersedes_batch_id": None,
    }


def calendar_rows():
    return [
        {
            "business_date": "2026-12-01",
            "operating_status": "expected_reporting_day",
            "source_reference": "branch schedule",
            "source_row_number": 2,
        },
        {
            "business_date": "2026-12-02",
            "operating_status": "expected_reporting_day",
            "source_reference": "branch schedule",
            "source_row_number": 3,
        },
        {
            "business_date": "2026-12-03",
            "operating_status": "expected_reporting_day",
            "source_reference": "branch schedule",
            "source_row_number": 4,
        },
    ]


def assortment_rows():
    return [
        {
            "product_id": PRODUCT_ID,
            "assortment_status": "assorted",
            "effective_start": "2026-12-01",
            "effective_end": "2026-12-01",
            "source_reference": "catalog",
            "source_row_number": 2,
        },
        {
            "product_id": PRODUCT_ID,
            "assortment_status": "not_assorted",
            "effective_start": "2026-12-02",
            "effective_end": "2026-12-02",
            "source_reference": "catalog",
            "source_row_number": 3,
        },
        {
            "product_id": PRODUCT_ID,
            "assortment_status": "assorted",
            "effective_start": "2026-12-03",
            "effective_end": "2026-12-03",
            "source_reference": "catalog",
            "source_row_number": 4,
        },
    ]


def approval_event(batch_value, actor="owner-user", digest=None):
    return {
        "event_type": "approved",
        "actor_id": actor,
        "occurred_at": batch_value["reviewed_at"],
        "reason": "Compared with branch records",
        "batch_sha256": digest or batch_value["content_sha256"],
    }


def build_contract(**overrides):
    values = {
        "branch_id": BRANCH_ID,
        "product_id": PRODUCT_ID,
        "start_date": START,
        "end_date": END,
        "calendar_batch": batch(
            "branch_calendar", 1, CALENDAR_DIGEST, "erp_calendar_export"
        ),
        "calendar_rows": calendar_rows(),
        "calendar_approval_events": [],
        "assortment_batch": batch(
            "product_assortment", 2, ASSORTMENT_DIGEST, "supplier_catalog_export"
        ),
        "assortment_rows": assortment_rows(),
        "assortment_approval_events": [],
    }
    values["calendar_approval_events"] = [
        approval_event(values["calendar_batch"])
    ]
    values["assortment_approval_events"] = [
        approval_event(values["assortment_batch"])
    ]
    values.update(overrides)
    return build_approved_operational_evidence_contract(**values)


class FakeQuery:
    def __init__(self, supabase, table):
        self.supabase = supabase
        self.table_name = table
        self.equals = {}
        self.less_or_equal = {}
        self.greater_or_equal = {}
        self.offset = 0
        self.limit = 1000

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.equals[key] = value
        return self

    def lte(self, key, value):
        self.less_or_equal[key] = value
        return self

    def gte(self, key, value):
        self.greater_or_equal[key] = value
        return self

    def order(self, *_args, **_kwargs):
        return self

    def range(self, start, end):
        self.offset = start
        self.limit = end - start + 1
        return self

    def execute(self):
        rows = list(self.supabase.data.get(self.table_name, []))
        for key, value in self.equals.items():
            rows = [row for row in rows if row.get(key) == value]
        for key, value in self.less_or_equal.items():
            rows = [row for row in rows if row.get(key) <= value]
        for key, value in self.greater_or_equal.items():
            rows = [row for row in rows if row.get(key) >= value]
        return SimpleNamespace(data=rows[self.offset:self.offset + self.limit])


class FakeSupabase:
    def __init__(self, data):
        self.data = data

    def table(self, table_name):
        return FakeQuery(self, table_name)


class TrustedOperationalEvidenceTests(unittest.TestCase):
    def test_builds_contract_from_approved_immutable_batches(self):
        result = build_contract()
        self.assertEqual(result["status"], "complete")
        self.assertTrue(result["operational_evidence_ready"])
        self.assertFalse(result["forecast_eligible"])
        self.assertEqual(
            result["evidence_classification"],
            "database_approved_immutable",
        )
        self.assertEqual(result["calendar"]["operating_days"], 3)
        self.assertEqual(
            [row["status"] for row in result["assortment"]["daily"]],
            ["assorted", "not_assorted", "assorted"],
        )
        self.assertEqual(
            result["provenance"]["calendar"]["content_sha256"],
            CALENDAR_DIGEST,
        )
        self.assertEqual(result["forecast_block_reason"], "sales_coverage_not_evaluated")

    def test_rejects_pending_batch(self):
        pending = batch("branch_calendar", 1, CALENDAR_DIGEST, "erp_calendar_export")
        pending["status"] = "pending"
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(calendar_batch=pending)

    def test_rejects_self_approved_batch(self):
        calendar = batch("branch_calendar", 1, CALENDAR_DIGEST, "erp_calendar_export")
        calendar["reviewed_by"] = calendar["submitted_by"]
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(calendar_batch=calendar)

    def test_requires_matching_approval_event_and_digest(self):
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(calendar_approval_events=[])
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(calendar_approval_events=[
                approval_event(batch(
                    "branch_calendar", 1, CALENDAR_DIGEST, "erp_calendar_export"
                ), digest="c" * 64)
            ])

    def test_rejects_batch_from_another_branch(self):
        calendar = batch("branch_calendar", 1, CALENDAR_DIGEST, "erp_calendar_export")
        calendar["supermarket_id"] = 101
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(calendar_batch=calendar)

    def test_rejects_batch_from_another_organization(self):
        assortment = batch(
            "product_assortment", 2, ASSORTMENT_DIGEST, "supplier_catalog_export"
        )
        assortment["organization_id"] = 11
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(assortment_batch=assortment)

    def test_rejects_unsupported_submission_contract_version(self):
        calendar = batch("branch_calendar", 1, CALENDAR_DIGEST, "erp_calendar_export")
        calendar["validator_version"] = "unknown-version"
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(calendar_batch=calendar)

    def test_rejects_calendar_with_a_missing_date(self):
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(calendar_rows=calendar_rows()[:-1])

    def test_rejects_duplicate_calendar_dates(self):
        rows = calendar_rows()
        rows.append(dict(rows[0]))
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(calendar_rows=rows)

    def test_rejects_calendar_with_unknown_status(self):
        rows = calendar_rows()
        rows[1]["operating_status"] = "maybe_open"
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(calendar_rows=rows)

    def test_rejects_assortment_gap(self):
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(assortment_rows=assortment_rows()[:1])

    def test_rejects_assortment_overlap(self):
        rows = assortment_rows()
        rows[1]["effective_start"] = "2026-12-01"
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(assortment_rows=rows)

    def test_rejects_assortment_rows_for_a_different_product(self):
        rows = assortment_rows()
        for row in rows:
            row["product_id"] = 999
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(assortment_rows=rows)

    def test_rejects_requested_period_outside_approved_batch_coverage(self):
        with self.assertRaises(TrustedOperationalEvidenceError):
            build_contract(start_date="2026-11-30")

    def test_authenticated_loader_uses_rls_and_returns_verified_contract(self):
        calendar = batch("branch_calendar", 1, CALENDAR_DIGEST, "erp_calendar_export")
        assortment = batch(
            "product_assortment", 2, ASSORTMENT_DIGEST, "supplier_catalog_export"
        )
        fake = FakeSupabase({
            "operational_evidence_batches": [calendar, assortment],
            "branch_operating_calendar_evidence": [
                {**row, "batch_id": 1} for row in calendar_rows()
            ],
            "branch_product_assortment_evidence": [
                {**row, "batch_id": 2} for row in assortment_rows()
            ],
            "operational_evidence_review_events": [
                {**approval_event(calendar), "batch_id": 1},
                {**approval_event(assortment), "batch_id": 2},
            ],
        })
        principal = {
            "user_id": "analyst-user",
            "branches": [{"id": BRANCH_ID, "organization_id": 10, "is_active": True}],
            "permissions_by_branch": {
                str(BRANCH_ID): ["operational_evidence.read"]
            },
            "is_super_admin": False,
        }
        result = load_approved_operational_evidence_contract(
            fake,
            principal,
            branch_id=BRANCH_ID,
            product_id=PRODUCT_ID,
            start_date=START,
            end_date=END,
        )
        self.assertTrue(result["operational_evidence_ready"])
        self.assertFalse(result["forecast_eligible"])

    def test_loader_fails_closed_without_evidence_read_permission(self):
        class NeverUsedSupabase:
            def table(self, _name):
                raise AssertionError("No database query should run without permission")

        result = load_approved_operational_evidence_contract(
            NeverUsedSupabase(),
            {"user_id": "employee-user", "permissions_by_branch": {}},
            branch_id=BRANCH_ID,
            product_id=PRODUCT_ID,
            start_date=START,
            end_date=END,
        )
        self.assertFalse(result["operational_evidence_ready"])
        self.assertFalse(result["forecast_eligible"])
        self.assertIn("permiso", result["reason"])


if __name__ == "__main__":
    unittest.main()
