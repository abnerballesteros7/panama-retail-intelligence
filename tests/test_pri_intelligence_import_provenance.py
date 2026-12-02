"""Tests for authenticated daily-sales import provenance completeness."""
import unittest
from types import SimpleNamespace

from src.pri_intelligence.import_provenance import (
    load_daily_sales_import_completeness,
)

BRANCH = 10
IMPORT_ID = 70
UPLOADER = "uploader-user"
START = "2026-12-01"
END = "2026-12-03"


def batch(kind, batch_id, digest, category):
    return {
        "id": batch_id,
        "organization_id": 1,
        "supermarket_id": BRANCH,
        "evidence_kind": kind,
        "source_category": category,
        "source_reference": "approved ERP export",
        "original_filename": "scope.csv",
        "content_sha256": digest,
        "byte_size": 100,
        "coverage_start": START,
        "coverage_end": END,
        "validator_version": "pri-evidence-submission-v1",
        "validation_status": "passed",
        "status": "approved",
        "submitted_by": "manager-user",
        "submitted_at": "2026-12-01T08:00:00Z",
        "reviewed_by": "owner-user",
        "reviewed_at": "2026-12-01T09:00:00Z",
        "review_reason": "Revisado contra registros operativos",
        "supersedes_batch_id": None,
    }


def evidence_rows():
    calendar = [
        {"batch_id": 1, "business_date": day,
         "operating_status": "expected_reporting_day",
         "source_reference": "branch schedule", "source_row_number": index + 2}
        for index, day in enumerate((START, "2026-12-02", END))
    ]
    assortment = [
        {"batch_id": 2, "product_id": 100,
         "assortment_status": "assorted",
         "effective_start": START, "effective_end": END,
         "source_reference": "catalog", "source_row_number": 2},
        {"batch_id": 2, "product_id": 200,
         "assortment_status": "assorted",
         "effective_start": "2026-11-01", "effective_end": "2026-11-30",
         "source_reference": "catalog", "source_row_number": 3},
    ]
    return calendar, assortment


def event(batch_value, batch_id):
    return {
        "batch_id": batch_id,
        "event_type": "approved",
        "actor_id": batch_value["reviewed_by"],
        "occurred_at": batch_value["reviewed_at"],
        "reason": batch_value["review_reason"],
        "batch_sha256": batch_value["content_sha256"],
    }


def principal():
    return {
        "user_id": "analyst-user",
        "is_super_admin": False,
        "branches": [{"id": BRANCH, "organization_id": 1, "is_active": True}],
        "permissions_by_branch": {
            str(BRANCH): ["imports.read", "sales.read", "operational_evidence.read"]
        },
    }


def base_data(rows_processed=3, rows_failed=0, status="completed"):
    calendar_batch = batch("branch_calendar", 1, "a" * 64, "erp_calendar_export")
    assortment_batch = batch("product_assortment", 2, "b" * 64, "catalog_export")
    calendar, assortment = evidence_rows()
    observations = [
        {"import_id": IMPORT_ID, "supermarket_id": BRANCH,
         "product_id": 100, "sale_date": day, "quantity_sold": quantity,
         "total_amount": amount, "source_row_number": index + 2,
         "created_by": UPLOADER}
        for index, (day, quantity, amount) in enumerate([
            (START, 0, 0), ("2026-12-02", 2, 5), (END, 3, 8)
        ])
    ]
    return {
        "csv_imports": [{
            "id": IMPORT_ID, "supermarket_id": BRANCH, "uploaded_by": UPLOADER,
            "import_type": "daily_sales", "status": status,
            "rows_processed": rows_processed, "rows_failed": rows_failed,
            "coverage_start": START, "coverage_end": END,
        }],
        "daily_sales_import_observations": observations,
        "operational_evidence_batches": [calendar_batch, assortment_batch],
        "branch_operating_calendar_evidence": calendar,
        "branch_product_assortment_evidence": assortment,
        "operational_evidence_review_events": [
            event(calendar_batch, 1), event(assortment_batch, 2)
        ],
    }


class FakeQuery:
    def __init__(self, client, table):
        self.client = client
        self.table = table
        self.equals = {}
        self.less = {}
        self.greater = {}
        self.offset = 0
        self.page_size = 1000
        self.limit_count = None

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.equals[key] = value
        return self

    def lte(self, key, value):
        self.less[key] = value
        return self

    def gte(self, key, value):
        self.greater[key] = value
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, count):
        self.limit_count = count
        return self

    def range(self, start, end):
        self.offset = start
        self.page_size = end - start + 1
        return self

    def execute(self):
        rows = list(self.client.data.get(self.table, []))
        for key, value in self.equals.items():
            rows = [row for row in rows if row.get(key) == value]
        for key, value in self.less.items():
            rows = [row for row in rows if row.get(key) <= value]
        for key, value in self.greater.items():
            rows = [row for row in rows if row.get(key) >= value]
        if self.limit_count is not None:
            rows = rows[:self.limit_count]
        return SimpleNamespace(data=rows[self.offset:self.offset + self.page_size])


class FakeSupabase:
    def __init__(self, data):
        self.data = data

    def table(self, name):
        return FakeQuery(self, name)


class DailySalesImportProvenanceTests(unittest.TestCase):
    def _load(self, data=None, user=None, branch=BRANCH, import_id=IMPORT_ID):
        return load_daily_sales_import_completeness(
            FakeSupabase(data if data is not None else base_data()),
            user if user is not None else principal(),
            branch_id=branch,
            import_id=import_id,
        )

    def test_verified_when_every_approved_product_day_is_present(self):
        result = self._load()
        self.assertEqual(result["status"], "complete")
        self.assertTrue(result["completeness_verified"])
        self.assertEqual(result["expected_observations"], 3)
        self.assertEqual(result["received_observations"], 3)
        self.assertEqual(result["missing_observations"], 0)
        self.assertEqual(result["unexpected_observations"], 0)
        self.assertFalse(result["forecast_eligible"])
        self.assertEqual(result["provenance"]["calendar_batch_id"], 1)

    def test_missing_observation_is_not_synthesized_as_zero(self):
        data = base_data(rows_processed=2)
        data["daily_sales_import_observations"] = data["daily_sales_import_observations"][:2]
        result = self._load(data)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["missing_observations"], 1)
        self.assertFalse(result["completeness_verified"])
        self.assertFalse(result["forecast_eligible"])

    def test_rejected_rows_block_completeness(self):
        result = self._load(base_data(rows_failed=1))
        self.assertEqual(result["status"], "incomplete")
        self.assertIn("import_contains_rejected_rows", result["reason_codes"])

    def test_non_completed_import_is_unavailable(self):
        for import_status in ("processing", "partial", "failed"):
            with self.subTest(import_status=import_status):
                result = self._load(base_data(status=import_status))
                self.assertEqual(result["status"], "unavailable")
                self.assertFalse(result["forecast_eligible"])

    def test_observation_count_must_match_import_counter(self):
        result = self._load(base_data(rows_processed=2))
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("snapshots", result["reason"])

    def test_requires_all_three_read_permissions_before_database_access(self):
        user = principal()
        user["permissions_by_branch"][str(BRANCH)].remove("imports.read")

        class NeverUsed:
            def table(self, _name):
                raise AssertionError("No database reads are allowed.")

        result = load_daily_sales_import_completeness(
            NeverUsed(), user, branch_id=BRANCH, import_id=IMPORT_ID
        )
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("imports.read", result["reason"])

    def test_rejects_wrong_import_type(self):
        data = base_data()
        data["csv_imports"][0]["import_type"] = "inventory"
        result = self._load(data)
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("no es de ventas diarias", result["reason"])

    def test_rejects_wrong_branch_or_import_identity(self):
        data = base_data()
        data["csv_imports"][0]["supermarket_id"] = 99
        result = self._load(data)
        self.assertEqual(result["status"], "unavailable")

    def test_rejects_observation_from_different_uploader(self):
        data = base_data()
        data["daily_sales_import_observations"][0]["created_by"] = "other-user"
        result = self._load(data)
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("cargador", result["reason"])

    def test_rejects_duplicate_product_day_keys(self):
        data = base_data(rows_processed=4)
        duplicate = dict(data["daily_sales_import_observations"][0])
        duplicate["source_row_number"] = 5
        data["daily_sales_import_observations"].append(duplicate)
        result = self._load(data)
        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(result["completeness_verified"])
        self.assertIn("invalid_or_duplicate_observations", result["reason_codes"])

    def test_rejects_missing_approved_scope(self):
        data = base_data()
        data["operational_evidence_batches"] = []
        result = self._load(data)
        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(result["forecast_eligible"])

    def test_forecast_never_activates_for_complete_import(self):
        result = self._load()
        self.assertTrue(result["completeness_verified"])
        self.assertFalse(result["forecast_eligible"])


if __name__ == "__main__":
    unittest.main()
