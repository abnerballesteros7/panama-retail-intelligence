"""Offline tests for the persistent operational evidence workspace boundary."""
import unittest

from src.operational_evidence import (
    _assortment_rows_for_submission,
    _calendar_rows_for_submission,
    _can_review_batch,
    _evidence_branches,
    _safe_filename,
)


class OperationalEvidenceScopeTests(unittest.TestCase):
    def test_only_active_branches_with_evidence_permissions_are_listed(self):
        principal = {
            "user_id": "owner-user",
            "branches": [
                {"id": 11, "organization_id": 7, "is_active": True},
                {"id": 12, "organization_id": 7, "is_active": False},
                {"id": 13, "organization_id": 8, "is_active": True},
                {"id": None, "organization_id": 7, "is_active": True},
            ],
            "permissions_by_branch": {
                "11": ["operational_evidence.read", "operational_evidence.submit"],
                "13": ["sales.read"],
            },
            "permissions_by_organization": {},
            "is_super_admin": False,
        }
        self.assertEqual(
            [branch["id"] for branch in _evidence_branches(principal)],
            [11],
        )

    def test_manager_can_submit_and_read_but_not_review(self):
        principal = {
            "user_id": "manager-user",
            "branches": [{"id": 11, "organization_id": 7, "is_active": True}],
            "permissions_by_branch": {
                "11": ["operational_evidence.read", "operational_evidence.submit"]
            },
            "is_super_admin": False,
        }
        self.assertEqual([b["id"] for b in _evidence_branches(principal)], [11])
        self.assertFalse(_can_review_batch(
            principal, 11, {"submitted_by": "owner-user"}
        ))

    def test_analyst_read_only_role_can_open_evidence_history(self):
        principal = {
            "user_id": "analyst-user",
            "branches": [{"id": 11, "organization_id": 7, "is_active": True}],
            "permissions_by_branch": {"11": ["operational_evidence.read"]},
            "is_super_admin": False,
        }
        self.assertEqual([b["id"] for b in _evidence_branches(principal)], [11])

    def test_employee_without_evidence_permissions_sees_no_branch(self):
        principal = {
            "user_id": "employee-user",
            "branches": [{"id": 11, "organization_id": 7, "is_active": True}],
            "permissions_by_branch": {"11": ["sales.read", "inventory.read"]},
            "is_super_admin": False,
        }
        self.assertEqual(_evidence_branches(principal), [])

    def test_empty_or_invalid_principal_fails_closed(self):
        self.assertEqual(_evidence_branches({}), [])
        self.assertEqual(_evidence_branches(None), [])

    def test_submitter_cannot_review_own_batch(self):
        principal = {
            "user_id": "owner-user",
            "branches": [{"id": 11, "organization_id": 7, "is_active": True}],
            "permissions_by_branch": {"11": ["operational_evidence.review"]},
            "is_super_admin": False,
        }
        self.assertFalse(_can_review_batch(
            principal, 11, {"submitted_by": "owner-user"}
        ))
        self.assertTrue(_can_review_batch(
            principal, 11, {"submitted_by": "manager-user"}
        ))

    def test_calendar_rows_keep_source_line_provenance(self):
        rows = _calendar_rows_for_submission({
            "days": [{
                "date": "2026-12-01",
                "status": "expected_reporting_day",
                "source_reference": "POS close 001",
                "source_row_number": 2,
            }]
        })
        self.assertEqual(rows, [{
            "business_date": "2026-12-01",
            "operating_status": "expected_reporting_day",
            "source_reference": "POS close 001",
            "source_row_number": 2,
        }])

    def test_assortment_rows_resolve_sku_to_branch_product_id(self):
        rows = _assortment_rows_for_submission({
            "intervals": [{
                "sku": "SKU-1",
                "status": "assorted",
                "effective_from": "2026-12-01",
                "effective_to": "2026-12-31",
                "source_reference": "ERP export",
                "source_row": 2,
            }]
        }, {"sku-1": 123})
        self.assertEqual(rows[0]["product_id"], 123)
        self.assertEqual(rows[0]["effective_start"], "2026-12-01")
        self.assertEqual(rows[0]["source_row_number"], 2)

    def test_assortment_mapping_fails_if_catalog_changed_after_validation(self):
        with self.assertRaisesRegex(ValueError, "ya no pertenece"):
            _assortment_rows_for_submission({
                "intervals": [{
                    "sku": "SKU-1",
                    "status": "assorted",
                    "effective_from": "2026-12-01",
                    "effective_to": "2026-12-31",
                    "source_reference": "ERP export",
                    "source_row": 2,
                }]
            }, {})

    def test_filename_is_reduced_to_a_basename(self):
        self.assertEqual(_safe_filename(r"C:\\private\\exports\\calendar.csv"), "calendar.csv")
        self.assertIsNone(_safe_filename(None))


if __name__ == "__main__":
    unittest.main()
