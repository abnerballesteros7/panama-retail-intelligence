"""Offline tests for the direct Super Admin organization-user invitation flow."""
import unittest
from types import SimpleNamespace

from src.admin_user_invites import invite_organization_user


class FakeQuery:
    def __init__(self, client, table):
        self.client = client
        self.table = table
        self.operation = "select"
        self.payload = None
        self.filters = []

    def select(self, _columns="*"):
        return self

    def eq(self, column, value):
        self.filters.append((column, value))
        return self

    def limit(self, _count):
        return self

    def insert(self, payload):
        self.operation = "insert"
        self.payload = payload
        return self

    def delete(self):
        self.operation = "delete"
        return self

    def execute(self):
        rows = self.client.rows.setdefault(self.table, [])
        matches = [
            row for row in rows
            if all(row.get(column) == value for column, value in self.filters)
        ]
        if self.operation == "select":
            return SimpleNamespace(data=[dict(row) for row in matches])
        if self.operation == "insert":
            if self.client.fail_on_insert_table == self.table:
                raise RuntimeError("Injected insert failure")
            payloads = self.payload if isinstance(self.payload, list) else [self.payload]
            rows.extend(dict(item) for item in payloads)
            return SimpleNamespace(data=[dict(item) for item in payloads])
        if self.operation == "delete":
            if self.client.fail_on_delete_table == self.table:
                raise RuntimeError("Injected delete failure")
            self.client.rows[self.table] = [
                row for row in rows if row not in matches
            ]
            return SimpleNamespace(data=[dict(row) for row in matches])
        raise AssertionError(self.operation)


class FakeAdmin:
    def __init__(self):
        self.rows = {
            "organizations": [
                {"id": 6, "is_active": True},
                {"id": 7, "is_active": False},
            ],
            "roles": [
                {"id": 21, "organization_id": 6, "name": "Owner", "slug": "owner"},
                {"id": 22, "organization_id": 6, "name": "Manager", "slug": "manager"},
                {"id": 23, "organization_id": 6, "name": "Analyst", "slug": "analyst"},
                {"id": 24, "organization_id": 6, "name": "Employee", "slug": "employee"},
                {"id": 25, "organization_id": 6, "name": "Super Admin", "slug": "super_admin"},
                {"id": 26, "organization_id": 7, "name": "Manager", "slug": "manager"},
            ],
            "Supermarkets": [
                {"id": 11, "organization_id": 6, "is_active": True},
                {"id": 12, "organization_id": 6, "is_active": False},
                {"id": 14, "organization_id": 6, "is_active": True},
                {"id": 13, "organization_id": 7, "is_active": True},
            ],
            "profiles": [],
            "organization_members": [],
            "user_supermarket_access": [],
        }
        self.fail_on_insert_table = None
        self.fail_on_delete_table = None
        self.table_calls = []
        self.deleted_auth_users = []
        self.invited_email = None
        self.invitation_count = 0
        self.auth = SimpleNamespace(admin=SimpleNamespace(
            invite_user_by_email=self.invite_user_by_email,
            delete_user=self.delete_user,
        ))

    def table(self, name):
        self.table_calls.append(name)
        return FakeQuery(self, name)

    def invite_user_by_email(self, email, options=None):
        self.invitation_count += 1
        self.invited_email = email
        self.invitation_options = options
        return {"user": {"id": "created-user-uuid", "email": email}}

    def delete_user(self, user_id):
        self.deleted_auth_users.append(user_id)


class FakeSupabase:
    def __init__(self, role="super_admin", active=True, user_id="admin-uuid"):
        self.auth = SimpleNamespace(get_user=lambda: SimpleNamespace(
            user=SimpleNamespace(id=user_id) if user_id else None
        ))
        self.rows = {
            "profiles": [
                {"id": "admin-uuid", "role": role, "is_active": active}
            ] if user_id else []
        }

    def table(self, name):
        return FakeQuery(self, name)


def invite(admin=None, supabase=None, **overrides):
    values = {
        "admin": admin or FakeAdmin(),
        "supabase": supabase or FakeSupabase(),
        "organization_id": 6,
        "role_id": 22,
        "branch_ids": [11],
        "full_name": "Test User",
        "email": "new.user@example.com",
        "redirect_url": "https://pri.example.com/",
        "auth_users": [],
    }
    values.update(overrides)
    return invite_organization_user(**values)


class DirectAdminInvitationTests(unittest.TestCase):
    def test_active_super_admin_can_invite_each_organization_role(self):
        for role_id, slug in ((21, "owner"), (22, "manager"), (23, "analyst"), (24, "employee")):
            with self.subTest(role=slug):
                admin = FakeAdmin()
                user_id = invite(admin=admin, role_id=role_id)
                self.assertEqual(user_id, "created-user-uuid")
                self.assertEqual(admin.rows["profiles"][0]["role"], slug)
                self.assertEqual(admin.rows["organization_members"][0]["role"], slug)

    def test_owner_can_be_invited_without_branch_assignment(self):
        admin = FakeAdmin()
        invite(admin=admin, role_id=21, branch_ids=[])
        self.assertIsNone(admin.rows["profiles"][0]["supermarket_id"])
        self.assertEqual(admin.rows["user_supermarket_access"], [])

    def test_duplicate_branch_selection_is_rejected(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "sucursales duplicadas"):
            invite(admin=admin, branch_ids=[11, 11])
        self.assertEqual(admin.invitation_count, 0)

    def test_invitation_assigns_every_selected_branch(self):
        admin = FakeAdmin()
        invite(admin=admin, branch_ids=[11, 14])
        self.assertEqual(
            [row["supermarket_id"] for row in admin.rows["user_supermarket_access"]],
            [11, 14],
        )

    def test_non_super_admin_cannot_use_direct_invitation_service_or_read_privileged_data(self):
        admin = FakeAdmin()
        with self.assertRaises(PermissionError):
            invite(admin=admin, supabase=FakeSupabase(role="owner"))
        self.assertEqual(admin.table_calls, [])
        self.assertEqual(admin.invitation_count, 0)

    def test_inactive_super_admin_cannot_use_direct_invitation_service(self):
        with self.assertRaises(PermissionError):
            invite(supabase=FakeSupabase(active=False))

    def test_missing_authenticated_identity_is_rejected(self):
        with self.assertRaises(PermissionError):
            invite(supabase=FakeSupabase(user_id=""))

    def test_inactive_organization_is_rejected_before_inviting(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "inactiva"):
            invite(admin=admin, organization_id=7)
        self.assertEqual(admin.invitation_count, 0)

    def test_role_from_another_organization_is_rejected(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "no pertenece"):
            invite(admin=admin, role_id=26)
        self.assertEqual(admin.invitation_count, 0)

    def test_super_admin_role_cannot_be_assigned_as_organization_role(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "no pertenece"):
            invite(admin=admin, role_id=25)
        self.assertEqual(admin.invitation_count, 0)

    def test_inactive_branch_is_rejected(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "no está activa"):
            invite(admin=admin, branch_ids=[12])
        self.assertEqual(admin.invitation_count, 0)

    def test_cross_organization_branch_is_rejected(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "no está activa"):
            invite(admin=admin, branch_ids=[13])
        self.assertEqual(admin.invitation_count, 0)

    def test_non_owner_requires_at_least_one_branch(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "al menos una sucursal"):
            invite(admin=admin, branch_ids=[])
        self.assertEqual(admin.invitation_count, 0)

    def test_duplicate_auth_email_is_rejected_case_insensitively(self):
        admin = FakeAdmin()
        existing = SimpleNamespace(email="NEW.USER@EXAMPLE.COM")
        with self.assertRaisesRegex(ValueError, "Ya existe"):
            invite(admin=admin, auth_users=[existing])
        self.assertEqual(admin.invitation_count, 0)

    def test_boolean_identifiers_are_rejected_before_inviting(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "entero positivo"):
            invite(admin=admin, organization_id=True)
        with self.assertRaisesRegex(ValueError, "entero positivo"):
            invite(admin=admin, role_id=False)
        with self.assertRaisesRegex(ValueError, "entero positivo"):
            invite(admin=admin, branch_ids=[True])
        self.assertEqual(admin.invitation_count, 0)

    def test_fractional_and_non_numeric_identifiers_are_rejected(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "entero positivo"):
            invite(admin=admin, organization_id=6.5)
        with self.assertRaisesRegex(ValueError, "entero positivo"):
            invite(admin=admin, branch_ids=["11x"])
        self.assertEqual(admin.invitation_count, 0)

    def test_zero_and_negative_identifiers_are_rejected(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "entero positivo"):
            invite(admin=admin, organization_id=0)
        with self.assertRaisesRegex(ValueError, "entero positivo"):
            invite(admin=admin, role_id=-22)
        with self.assertRaisesRegex(ValueError, "entero positivo"):
            invite(admin=admin, branch_ids=[-11])
        self.assertEqual(admin.invitation_count, 0)

    def test_branch_ids_must_be_a_list_or_tuple(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "lista de identificadores"):
            invite(admin=admin, branch_ids="11")
        self.assertEqual(admin.invitation_count, 0)

    def test_invalid_email_and_name_are_rejected(self):
        with self.assertRaises(ValueError):
            invite(email="invalid")
        with self.assertRaises(ValueError):
            invite(full_name="A")

    def test_successful_invitation_creates_profile_membership_and_branch_access(self):
        admin = FakeAdmin()
        result = invite(admin=admin, branch_ids=[11])
        self.assertEqual(result, "created-user-uuid")
        self.assertEqual(admin.invited_email, "new.user@example.com")
        self.assertEqual(admin.invitation_options["redirect_to"], "https://pri.example.com/")
        self.assertEqual(admin.rows["profiles"][0]["id"], result)
        self.assertEqual(admin.rows["organization_members"][0]["role_id"], 22)
        self.assertEqual(admin.rows["user_supermarket_access"][0]["supermarket_id"], 11)

    def test_partial_failure_in_each_database_insert_compensates_auth_user(self):
        for table in ("profiles", "organization_members", "user_supermarket_access"):
            with self.subTest(table=table):
                admin = FakeAdmin()
                admin.fail_on_insert_table = table
                with self.assertRaisesRegex(RuntimeError, "pudo haberse enviado"):
                    invite(admin=admin)
                self.assertEqual(admin.deleted_auth_users, ["created-user-uuid"])
                self.assertEqual(admin.rows["profiles"], [])
                self.assertEqual(admin.rows["organization_members"], [])
                self.assertEqual(admin.rows["user_supermarket_access"], [])

    def test_incomplete_compensation_is_reported(self):
        admin = FakeAdmin()
        admin.fail_on_insert_table = "user_supermarket_access"
        admin.fail_on_delete_table = "profiles"
        with self.assertRaisesRegex(RuntimeError, "reversión quedó incompleta"):
            invite(admin=admin)
        self.assertEqual(len(admin.rows["profiles"]), 1)
        self.assertEqual(admin.deleted_auth_users, ["created-user-uuid"])

    def test_missing_auth_user_id_is_reported_as_ambiguous(self):
        admin = FakeAdmin()
        admin.invite_user_by_email = lambda *_args, **_kwargs: {"user": None}
        admin.auth.admin.invite_user_by_email = admin.invite_user_by_email
        with self.assertRaisesRegex(RuntimeError, "resultado de la invitación"):
            invite(admin=admin)
        self.assertEqual(admin.rows["profiles"], [])


if __name__ == "__main__":
    unittest.main()
