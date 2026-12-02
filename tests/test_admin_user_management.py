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

    def execute(self):
        key = (self.table_name, tuple(sorted(self.filters.items())))
        return FakeResponse(self.admin.responses.get(key, []))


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


if __name__ == "__main__":
    unittest.main()
