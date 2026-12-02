"""Tests for permanent account deletion safety checks."""

import unittest

from src.admin_user_management import account_deletion_blockers


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    def __init__(self, admin, table):
        self.admin = admin
        self.table_name = table
        self.filters = {}
        self.start = 0
        self.end = None

    def select(self, _columns):
        return self

    def eq(self, column, value):
        self.filters[column] = value
        return self

    def neq(self, column, value):
        self.filters[f"not_{column}"] = value
        return self

    def limit(self, _count):
        return self

    def order(self, _column, **_kwargs):
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        return self

    def execute(self):
        key = (self.table_name, tuple(sorted(self.filters.items())))
        rows = self.admin.responses.get(key, [])
        if self.end is not None:
            rows = rows[self.start:self.end + 1]
        return FakeResponse(rows)


class FakeAdmin:
    def __init__(self, responses=None):
        self.responses = responses or {}

    def table(self, name):
        return FakeQuery(self, name)


class AccountDeletionBlockersTests(unittest.TestCase):
    def test_no_blockers_when_user_has_no_referenced_data_or_owner_membership(self):
        self.assertEqual(account_deletion_blockers(FakeAdmin(), "user-1"), [])

    def test_import_history_blocks_deletion(self):
        responses = {
            ("csv_imports", (("uploaded_by", "user-1"),)): [{"id": 1}],
        }
        blockers = account_deletion_blockers(FakeAdmin(responses), "user-1")
        self.assertEqual(len(blockers), 1)
        self.assertIn("importaciones", blockers[0])

    def test_inventory_movement_history_blocks_deletion(self):
        responses = {
            ("inventory_movements", (("created_by", "user-1"),)): [{"id": 9}],
        }
        blockers = account_deletion_blockers(FakeAdmin(responses), "user-1")
        self.assertEqual(len(blockers), 1)
        self.assertIn("movimientos de inventario", blockers[0])

    def test_last_active_owner_cannot_be_deleted(self):
        responses = {
            ("organization_members", (
                ("is_active", True),
                ("role", "owner"),
                ("user_id", "user-1"),
            )): [{"organization_id": 42}],
        }
        blockers = account_deletion_blockers(FakeAdmin(responses), "user-1")
        self.assertEqual(len(blockers), 1)
        self.assertIn("último Owner activo", blockers[0])
        self.assertIn("42", blockers[0])

    def test_owner_can_be_deleted_when_another_active_owner_exists(self):
        responses = {
            ("organization_members", (
                ("is_active", True),
                ("role", "owner"),
                ("user_id", "user-1"),
            )): [{"organization_id": 42}],
            ("organization_members", (
                ("is_active", True),
                ("not_user_id", "user-1"),
                ("organization_id", 42),
                ("role", "owner"),
            )): [{"user_id": "user-2"}],
        }
        self.assertEqual(
            account_deletion_blockers(FakeAdmin(responses), "user-1"),
            [],
        )

    def test_multiple_data_constraints_are_all_reported(self):
        responses = {
            ("csv_imports", (("uploaded_by", "user-1"),)): [{"id": 1}],
            ("inventory_movements", (("created_by", "user-1"),)): [{"id": 9}],
            ("organization_members", (
                ("is_active", True),
                ("role", "owner"),
                ("user_id", "user-1"),
            )): [{"organization_id": 42}],
        }
        blockers = account_deletion_blockers(FakeAdmin(responses), "user-1")
        self.assertEqual(len(blockers), 3)


class RecordingQuery:
    def __init__(self, admin, table):
        self.admin = admin
        self.table_name = table
        self.operation = None
        self.payload = None
        self.filters = []

    def update(self, payload):
        self.operation = "update"
        self.payload = payload
        return self

    def delete(self):
        self.operation = "delete"
        return self

    def eq(self, column, value):
        self.filters.append(("eq", column, value))
        return self

    def in_(self, column, values):
        self.filters.append(("in", column, values))
        return self

    def execute(self):
        record = {
            "table": self.table_name,
            "operation": self.operation,
            "payload": self.payload,
            "filters": self.filters,
        }
        self.admin.calls.append(record)
        if self.admin.failure_table == self.table_name and self.admin.failure_operation == self.operation:
            raise RuntimeError("simulated database failure")
        return FakeResponse([])


class RecordingAdmin:
    def __init__(self, failure_table=None, failure_operation=None):
        self.calls = []
        self.failure_table = failure_table
        self.failure_operation = failure_operation

    def table(self, name):
        return RecordingQuery(self, name)


class UserEditRollbackTests(unittest.TestCase):
    def setUp(self):
        self.membership = {"id": 8, "role_id": 3, "role": "analyst"}
        self.profile = {
            "full_name": "Original Name",
            "role": "analyst",
            "supermarket_id": 11,
        }
        self.branch_accesses = [
            {"supermarket_id": 11, "is_active": True, "created_at": "2026-01-01"},
            {"supermarket_id": 12, "is_active": False, "created_at": "2026-01-02"},
        ]

    def test_restores_existing_rows_in_place_and_deletes_only_new_rows(self):
        from src.admin_user_management import restore_user_edit_state

        admin = RecordingAdmin()
        failures = restore_user_edit_state(
            admin, "user-1", self.membership, self.profile,
            self.branch_accesses, [13],
        )

        self.assertEqual(failures, [])
        self.assertEqual(len(admin.calls), 5)
        access_updates = [
            call for call in admin.calls
            if call["table"] == "user_supermarket_access"
            and call["operation"] == "update"
        ]
        self.assertEqual(len(access_updates), 2)
        self.assertEqual(
            [call["payload"]["is_active"] for call in access_updates],
            [True, False],
        )
        access_deletes = [
            call for call in admin.calls
            if call["table"] == "user_supermarket_access"
            and call["operation"] == "delete"
        ]
        self.assertEqual(len(access_deletes), 1)
        self.assertIn(("in", "supermarket_id", [13]), access_deletes[0]["filters"])
        self.assertFalse(any(
            call["table"] == "user_supermarket_access"
            and call["operation"] == "delete"
            and ("in", "supermarket_id", [11, 12]) in call["filters"]
            for call in admin.calls
        ))

    def test_restores_after_early_failure_when_no_new_branch_rows_exist(self):
        from src.admin_user_management import restore_user_edit_state

        admin = RecordingAdmin()
        failures = restore_user_edit_state(
            admin, "user-1", self.membership, self.profile,
            self.branch_accesses, [],
        )

        self.assertEqual(failures, [])
        self.assertFalse(any(
            call["table"] == "user_supermarket_access"
            and call["operation"] == "delete"
            for call in admin.calls
        ))
        self.assertTrue(any(
            call["table"] == "profiles" and call["operation"] == "update"
            for call in admin.calls
        ))

    def test_continues_restoration_and_reports_failures(self):
        from src.admin_user_management import restore_user_edit_state

        admin = RecordingAdmin(
            failure_table="organization_members",
            failure_operation="update",
        )
        failures = restore_user_edit_state(
            admin, "user-1", self.membership, self.profile,
            self.branch_accesses, [13],
        )

        self.assertEqual(len(failures), 1)
        self.assertIn("membresía", failures[0])
        self.assertTrue(any(
            call["table"] == "profiles" and call["operation"] == "update"
            for call in admin.calls
        ))
        self.assertEqual(len(admin.calls), 5)


class ActiveOwnerTransitionBlockerTests(unittest.TestCase):
    def _responses(self, other_owners=None):
        return {
            ("organization_members", (
                ("is_active", True),
                ("role", "owner"),
                ("user_id", "user-1"),
            )): [{"organization_id": 42}],
            ("organization_members", (
                ("is_active", True),
                ("not_user_id", "user-1"),
                ("organization_id", 42),
                ("role", "owner"),
            )): other_owners or [],
        }

    def test_last_owner_cannot_be_demoted(self):
        from src.admin_user_management import active_owner_transition_blockers

        blockers = active_owner_transition_blockers(
            FakeAdmin(self._responses()), "user-1", "manager", True
        )
        self.assertEqual(len(blockers), 1)
        self.assertIn("último Owner activo", blockers[0])

    def test_last_owner_cannot_be_deactivated(self):
        from src.admin_user_management import active_owner_transition_blockers

        blockers = active_owner_transition_blockers(
            FakeAdmin(self._responses()), "user-1", "owner", False
        )
        self.assertEqual(len(blockers), 1)

    def test_owner_transition_allowed_when_another_active_owner_exists(self):
        from src.admin_user_management import active_owner_transition_blockers

        blockers = active_owner_transition_blockers(
            FakeAdmin(self._responses([{"user_id": "user-2"}])),
            "user-1",
            "manager",
            True,
        )
        self.assertEqual(blockers, [])

    def test_noop_owner_assignment_does_not_query_or_block(self):
        from src.admin_user_management import active_owner_transition_blockers

        blockers = active_owner_transition_blockers(
            FakeAdmin(), "user-1", "owner", True
        )
        self.assertEqual(blockers, [])


if __name__ == "__main__":
    unittest.main()
