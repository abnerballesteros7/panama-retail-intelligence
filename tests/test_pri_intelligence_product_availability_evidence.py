"""Tests for the approved product availability evidence adapter."""
from types import SimpleNamespace
import unittest

from src.pri_intelligence.product_availability_evidence import (
    SUBMISSION_CONTRACT_VERSION,
    ProductAvailabilityEvidenceError,
    build_approved_product_availability_contract,
    load_approved_product_availability_contract,
)

BRANCH = 100
PRODUCT = 200
START = "2026-12-01"
END = "2026-12-02"
DIGEST = "a" * 64


def make_batch(**overrides):
    batch = {
        "id": 1,
        "organization_id": 10,
        "supermarket_id": BRANCH,
        "evidence_kind": "product_availability",
        "source_category": "pos_availability_export",
        "source_reference": "POS export 2026-12",
        "original_filename": "availability.csv",
        "content_sha256": DIGEST,
        "byte_size": 128,
        "coverage_start": START,
        "coverage_end": END,
        "validator_version": "pri-availability-submission-v1",
        "validation_status": "passed",
        "status": "approved",
        "submitted_by": "manager-user",
        "submitted_at": "2026-12-02T10:00:00Z",
        "reviewed_by": "owner-user",
        "reviewed_at": "2026-12-02T11:00:00Z",
        "review_reason": "Compared with POS close report",
    }
    batch.update(overrides)
    return batch


def make_row(**overrides):
    row = {
        "id": 10,
        "organization_id": 10,
        "supermarket_id": BRANCH,
        "batch_id": 1,
        "product_id": PRODUCT,
        "observation_kind": "interval",
        "availability_status": "confirmed_available",
        "observed_at": None,
        "starts_at": "2026-12-01T00:00:00-05:00",
        "ends_at": "2026-12-03T00:00:00-05:00",
        "source_reference": "POS availability export row 2",
        "source_row_number": 2,
    }
    row.update(overrides)
    return row


def make_approval(**overrides):
    event = {
        "batch_id": 1,
        "event_type": "approved",
        "actor_id": "owner-user",
        "occurred_at": "2026-12-02T11:00:00Z",
        "reason": "Compared with POS close report",
        "batch_sha256": DIGEST,
    }
    event.update(overrides)
    return event


def build(**overrides):
    values = {
        "branch_id": BRANCH,
        "product_id": PRODUCT,
        "start_date": START,
        "end_date": END,
        "calendar_dates": [START, END],
        "assortment_dates": [START, END],
        "batch": make_batch(),
        "rows": [make_row()],
        "approval_events": [make_approval()],
    }
    values.update(overrides)
    return build_approved_product_availability_contract(**values)


class FakeQuery:
    def __init__(self, client, table):
        self.client = client
        self.table_name = table
        self.filters = []
        self.offset = 0
        self.limit = 1000

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters.append(("eq", key, value))
        return self

    def lte(self, key, value):
        self.filters.append(("lte", key, value))
        return self

    def gte(self, key, value):
        self.filters.append(("gte", key, value))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def range(self, start, end):
        self.offset = start
        self.limit = end - start + 1
        return self

    def execute(self):
        rows = list(self.client.data.get(self.table_name, []))
        for operator, key, value in self.filters:
            if operator == "eq":
                rows = [row for row in rows if row.get(key) == value]
            elif operator == "lte":
                rows = [row for row in rows if row.get(key) <= value]
            elif operator == "gte":
                rows = [row for row in rows if row.get(key) >= value]
        return SimpleNamespace(data=rows[self.offset:self.offset + self.limit])


class FakeSupabase:
    def __init__(self, data):
        self.data = data
        self.queried_tables = []

    def table(self, table_name):
        self.queried_tables.append(table_name)
        return FakeQuery(self, table_name)


def principal():
    return {
        "is_super_admin": False,
        "branches": [{"id": BRANCH}],
        "permissions_by_branch": {str(BRANCH): ["operational_evidence.read"]},
    }


class ProductAvailabilityEvidenceTests(unittest.TestCase):
    def test_submission_contract_version_matches_database_rpc(self):
        self.assertEqual(SUBMISSION_CONTRACT_VERSION, "pri-availability-submission-v1")

    def test_builds_classification_from_approved_interval(self):
        result = build()
        self.assertEqual(result["status"], "availability_classified")
        self.assertTrue(result["availability_evidence_ready"])
        self.assertFalse(result["forecast_eligible"])
        self.assertEqual(result["classification"]["counts"]["confirmed_available"], 2)
        self.assertEqual(result["provenance"]["batch_id"], 1)
        self.assertEqual(result["provenance"]["row_count"], 1)

    def test_point_observation_never_proves_full_day_availability(self):
        row = make_row(
            observation_kind="point",
            availability_status="confirmed_available",
            observed_at="2026-12-01T10:00:00-05:00",
            starts_at=None,
            ends_at=None,
        )
        result = build(rows=[row])
        self.assertEqual(result["classification"]["counts"]["unknown"], 2)
        self.assertFalse(result["availability_evidence_ready"])
        self.assertFalse(result["forecast_eligible"])

    def test_confirmed_stockout_interval_is_preserved(self):
        row = make_row(
            availability_status="confirmed_stockout",
            starts_at="2026-12-01T10:00:00-05:00",
            ends_at="2026-12-01T11:00:00-05:00",
        )
        result = build(rows=[row])
        self.assertEqual(result["classification"]["daily"][0]["status"], "confirmed_stockout")
        self.assertEqual(result["classification"]["daily"][1]["status"], "unknown")

    def test_possible_stockout_point_remains_only_a_signal(self):
        row = make_row(
            observation_kind="point",
            availability_status="possible_stockout",
            observed_at="2026-12-01T10:00:00-05:00",
            starts_at=None,
            ends_at=None,
        )
        result = build(rows=[row])
        self.assertEqual(result["classification"]["daily"][0]["status"], "possible_stockout")
        self.assertEqual(result["classification"]["daily"][1]["status"], "unknown")

    def test_rejects_pending_batch(self):
        with self.assertRaises(ProductAvailabilityEvidenceError):
            build(batch=make_batch(status="pending"))

    def test_rejects_self_approval(self):
        batch = make_batch(reviewed_by="manager-user")
        with self.assertRaises(ProductAvailabilityEvidenceError):
            build(batch=batch)

    def test_requires_matching_approval_event_digest(self):
        with self.assertRaises(ProductAvailabilityEvidenceError):
            build(approval_events=[make_approval(batch_sha256="b" * 64)])

    def test_rejects_wrong_tenant_child_row(self):
        with self.assertRaises(ProductAvailabilityEvidenceError):
            build(rows=[make_row(organization_id=999)])

    def test_rejects_wrong_product_child_row(self):
        with self.assertRaises(ProductAvailabilityEvidenceError):
            build(rows=[make_row(product_id=999)])

    def test_rejects_naive_timestamps(self):
        row = make_row(
            starts_at="2026-12-01T10:00:00",
            ends_at="2026-12-01T11:00:00",
        )
        with self.assertRaises(ProductAvailabilityEvidenceError):
            build(rows=[row])

    def test_rejects_batch_that_does_not_cover_requested_period(self):
        with self.assertRaises(ProductAvailabilityEvidenceError):
            build(batch=make_batch(coverage_end="2026-12-01"))

    def test_loader_uses_authenticated_client_and_returns_contract(self):
        batch = make_batch()
        client = FakeSupabase({
            "operational_evidence_batches": [batch],
            "branch_product_availability_evidence": [make_row()],
            "operational_evidence_review_events": [make_approval()],
        })
        result = load_approved_product_availability_contract(
            client,
            principal(),
            branch_id=BRANCH,
            product_id=PRODUCT,
            start_date=START,
            end_date=END,
            calendar_dates=[START, END],
            assortment_dates=[START, END],
        )
        self.assertEqual(result["status"], "availability_classified")
        self.assertFalse(result["forecast_eligible"])
        self.assertIn("operational_evidence_batches", client.queried_tables)
        self.assertIn("branch_product_availability_evidence", client.queried_tables)
        self.assertIn("operational_evidence_review_events", client.queried_tables)

    def test_loader_fails_closed_when_no_unique_approved_batch_exists(self):
        client = FakeSupabase({"operational_evidence_batches": []})
        result = load_approved_product_availability_contract(
            client,
            principal(),
            branch_id=BRANCH,
            product_id=PRODUCT,
            start_date=START,
            end_date=END,
            calendar_dates=[START, END],
            assortment_dates=[START, END],
        )
        self.assertEqual(result["status"], "incomplete_availability_evidence")
        self.assertFalse(result["availability_evidence_ready"])
        self.assertFalse(result["forecast_eligible"])

    def test_loader_rejects_missing_permission_before_querying(self):
        client = FakeSupabase({})
        unauthorized = {
            "is_super_admin": False,
            "branches": [{"id": BRANCH}],
            "permissions_by_branch": {str(BRANCH): []},
        }
        result = load_approved_product_availability_contract(
            client,
            unauthorized,
            branch_id=BRANCH,
            product_id=PRODUCT,
            start_date=START,
            end_date=END,
            calendar_dates=[START, END],
            assortment_dates=[START, END],
        )
        self.assertFalse(result["availability_evidence_ready"])
        self.assertEqual(client.queried_tables, [])


if __name__ == "__main__":
    unittest.main()
