"""Offline validation for Owner-submitted access requests and Super Admin review."""
import unittest
from types import SimpleNamespace

from src.user_access_requests import (
    ALLOWED_REQUEST_ROLES,
    _active_organization_branches,
    _active_owner_organizations,
    _approve_request,
    _auth_user_id,
    _definitive_auth_rejection_status,
    _definitive_auth_email_delivery_rejection,
    _reject_request,
    render_admin_access_requests,
    valid_email,
)


class FakeQuery:
    def __init__(self, client, table):
        self.client = client
        self.table = table
        self.operation = "select"
        self.payload = None
        self.filters = []
        self.columns = "*"

    def select(self, columns="*"):
        self.columns = columns
        return self

    def insert(self, payload):
        self.operation, self.payload = "insert", payload
        return self

    def update(self, payload):
        self.operation, self.payload = "update", payload
        return self

    def delete(self):
        self.operation = "delete"
        return self

    def eq(self, column, value):
        self.filters.append((column, value))
        return self

    def limit(self, _count):
        return self

    def order(self, _column, **_kwargs):
        return self

    def execute(self):
        rows = self.client.rows.setdefault(self.table, [])
        matches = [
            row for row in rows
            if all(row.get(column) == value for column, value in self.filters)
        ]
        if (
            self.operation == "insert"
            and getattr(self.client, "fail_on_insert_table", None) == self.table
        ):
            raise RuntimeError(f"Injected insert failure for {self.table}")
        if (
            self.operation == "delete"
            and getattr(self.client, "fail_on_delete_table", None) == self.table
        ):
            raise RuntimeError(f"Injected delete failure for {self.table}")
        if self.operation == "select":
            return SimpleNamespace(data=[dict(row) for row in matches])
        if self.operation == "insert":
            rows.append(dict(self.payload))
            return SimpleNamespace(data=[dict(self.payload)])
        if self.operation == "update":
            for row in matches:
                row.update(self.payload)
            return SimpleNamespace(
                data=[{"id": row.get("id")} for row in matches]
            )
        if self.operation == "delete":
            self.client.rows[self.table] = [
                row for row in rows if row not in matches
            ]
            return SimpleNamespace(data=[dict(row) for row in matches])
        raise AssertionError(f"Unsupported operation: {self.operation}")


class FakeRpc:
    def __init__(self, admin, function_name, params):
        self.admin = admin
        self.function_name = function_name
        self.params = params

    def execute(self):
        request_id = self.params["p_request_id"]
        rows = self.admin.rows["user_access_requests"]
        if self.function_name == "claim_user_access_request":
            matches = [
                row for row in rows
                if row.get("id") == request_id and row.get("status") == "pending"
            ]
            if not matches:
                return SimpleNamespace(data=False)
            matches[0]["status"] = "processing"
            return SimpleNamespace(data=True)

        if self.function_name == "reopen_user_access_request_if_no_auth_user":
            matches = [
                row for row in rows
                if row.get("id") == request_id and row.get("status") == "processing"
            ]
            if not matches:
                return SimpleNamespace(data=False)
            email = str(matches[0].get("email") or "").lower()
            if any(
                str(user.get("email") or "").lower() == email
                for user in self.admin.auth_users
            ):
                return SimpleNamespace(data=False)
            matches[0]["status"] = "pending"
            return SimpleNamespace(data=True)

        raise AssertionError(f"Unexpected RPC: {self.function_name}")


class FakeAdmin:
    def __init__(self):
        self.fail_on_insert_table = None
        self.fail_on_delete_table = None
        self.table_calls = []
        self.deleted_auth_users = []
        self.rows = {
            "organizations": [{"id": 6, "is_active": True}],
            "Supermarkets": [
                {"id": 11, "organization_id": 6, "is_active": True}
            ],
            "roles": [
                {"id": 21, "organization_id": 6, "name": "Manager", "slug": "manager"}
            ],
            "user_access_requests": [{"id": 31, "status": "pending"}],
            "profiles": [],
            "organization_members": [],
            "user_supermarket_access": [],
        }
        self.invited_email = None
        self.auth_users = []
        self.invitation_count = 0
        self.invitation_options = None
        self.auth = SimpleNamespace(admin=SimpleNamespace(
            invite_user_by_email=self.invite_user_by_email,
            delete_user=self.delete_user,
        ))

    def delete_user(self, user_id):
        self.deleted_auth_users.append(user_id)

    def rpc(self, function_name, params):
        return FakeRpc(self, function_name, params)

    def table(self, name):
        self.table_calls.append(name)
        return FakeQuery(self, name)

    def invite_user_by_email(self, email, options=None):
        self.invitation_count += 1
        self.invited_email = email
        self.invitation_options = options
        return {"user": {"id": "new-auth-user-uuid", "email": email}}


class FakeSupabase:
    def __init__(self, role="super_admin", active=True):
        self.auth = SimpleNamespace(
            get_user=lambda: SimpleNamespace(
                user=SimpleNamespace(id="reviewer-uuid")
            )
        )
        self.rows = {
            "profiles": [{"id": "reviewer-uuid", "role": role, "is_active": active}]
        }

    def table(self, name):
        return FakeQuery(self, name)


def request(status="pending"):
    return {
        "id": 31,
        "organization_id": 6,
        "branch_id": 11,
        "requested_role_id": 21,
        "email": "staff@example.com",
        "full_name": "Staff Member",
        "status": status,
    }


class UserAccessRequestValidationTests(unittest.TestCase):
    def test_valid_email(self):
        self.assertTrue(valid_email("person@example.com"))
        self.assertTrue(valid_email("person.name+pri@company.com"))

    def test_invalid_email(self):
        self.assertFalse(valid_email(""))
        self.assertFalse(valid_email("not-an-email"))
        self.assertFalse(valid_email("person@"))
        self.assertFalse(valid_email("@company.com"))

    def test_only_non_privileged_organization_roles_can_be_requested(self):
        self.assertEqual(ALLOWED_REQUEST_ROLES, ("manager", "analyst", "employee"))
        self.assertNotIn("owner", ALLOWED_REQUEST_ROLES)
        self.assertNotIn("super_admin", ALLOWED_REQUEST_ROLES)

    def test_owner_scope_only_includes_active_managed_organizations(self):
        principal = {
            "is_super_admin": False,
            "organizations": [
                {"id": 6, "name": "Org A", "is_active": True},
                {"id": 7, "name": "Org B", "is_active": True},
                {"id": 8, "name": "Inactive", "is_active": False},
            ],
            "permissions_by_organization": {
                "6": ["organization.manage", "branches.manage"],
                "7": ["branches.manage"],
            },
        }
        self.assertEqual(
            [org["id"] for org in _active_owner_organizations(principal)], [6]
        )

    def test_branch_scope_is_limited_to_selected_active_organization(self):
        principal = {
            "is_super_admin": False,
            "organizations": [{"id": 6, "name": "Org A", "is_active": True}],
            "branches": [
                {"id": 11, "organization_id": 6, "is_active": True},
                {"id": 12, "organization_id": 7, "is_active": True},
                {"id": 13, "organization_id": 6, "is_active": False},
            ],
            "permissions_by_organization": {
                "6": ["organization.manage", "branches.manage"],
            },
        }
        self.assertEqual(
            [b["id"] for b in _active_organization_branches(principal, 6)], [11]
        )
        self.assertEqual(_active_organization_branches(principal, 7), [])

    def test_approval_creates_auth_profile_membership_and_branch_access(self):
        admin, supabase = FakeAdmin(), FakeSupabase()
        user_id = _approve_request(
            admin, supabase, request(), [], "https://pri.example.com"
        )
        self.assertEqual(user_id, "new-auth-user-uuid")
        self.assertEqual(admin.invited_email, "staff@example.com")
        self.assertEqual(admin.invitation_options["redirect_to"], "https://pri.example.com")
        self.assertEqual(admin.rows["profiles"][0]["id"], user_id)
        self.assertEqual(admin.rows["profiles"][0]["role"], "manager")
        self.assertEqual(admin.rows["organization_members"][0]["organization_id"], 6)
        self.assertEqual(admin.rows["organization_members"][0]["role_id"], 21)
        self.assertEqual(admin.rows["user_supermarket_access"][0]["supermarket_id"], 11)
        reviewed = admin.rows["user_access_requests"][0]
        self.assertEqual(reviewed["status"], "approved")
        self.assertEqual(reviewed["reviewed_by"], "reviewer-uuid")
        self.assertEqual(reviewed["processed_auth_user_id"], user_id)

    def test_approval_is_rejected_for_non_super_admin_before_privileged_reads(self):
        admin = FakeAdmin()
        with self.assertRaises(PermissionError):
            _approve_request(
                admin, FakeSupabase(role="owner"), request(), [],
                "https://pri.example.com"
            )
        self.assertEqual(admin.table_calls, [])
        self.assertEqual(admin.invitation_count, 0)

    def test_second_approval_cannot_claim_or_invite_same_request(self):
        admin, supabase = FakeAdmin(), FakeSupabase()
        _approve_request(
            admin, supabase, request(), [], "https://pri.example.com"
        )

        with self.assertRaisesRegex(ValueError, "reclamada o procesada"):
            _approve_request(
                admin, supabase, request(), [], "https://pri.example.com"
            )

        self.assertEqual(admin.invitation_count, 1)
        self.assertEqual(
            admin.rows["user_access_requests"][0]["status"], "approved"
        )

    def test_processing_request_recovers_when_no_auth_user_exists(self):
        admin = FakeAdmin()
        admin.rows["user_access_requests"][0].update({
            "status": "processing",
            "email": "staff@example.com",
        })
        result = admin.rpc(
            "reopen_user_access_request_if_no_auth_user",
            {"p_request_id": 31},
        ).execute()
        self.assertTrue(result.data)
        self.assertEqual(admin.rows["user_access_requests"][0]["status"], "pending")

    def test_processing_request_stays_locked_when_auth_user_exists(self):
        admin = FakeAdmin()
        admin.rows["user_access_requests"][0].update({
            "status": "processing",
            "email": "staff@example.com",
        })
        admin.auth_users.append({"email": "STAFF@example.com"})
        result = admin.rpc(
            "reopen_user_access_request_if_no_auth_user",
            {"p_request_id": 31},
        ).execute()
        self.assertFalse(result.data)
        self.assertEqual(admin.rows["user_access_requests"][0]["status"], "processing")

    def test_explicit_auth_4xx_rejection_releases_request_without_creating_user(self):
        class AuthRejected(Exception):
            status = 422

        admin = FakeAdmin()
        admin.invite_user_by_email = lambda *_args, **_kwargs: (
            (_ for _ in ()).throw(AuthRejected("email provider rejected request"))
        )
        admin.auth.admin.invite_user_by_email = admin.invite_user_by_email

        with self.assertRaisesRegex(RuntimeError, "HTTP 422"):
            _approve_request(
                admin, FakeSupabase(), request(), [], "https://pri.example.com"
            )

        row = admin.rows["user_access_requests"][0]
        self.assertEqual(row["status"], "pending")
        self.assertIn("HTTP 422", row["review_note"])
        self.assertEqual(admin.rows["profiles"], [])
        self.assertEqual(admin.rows["organization_members"], [])
        self.assertEqual(admin.rows["user_supermarket_access"], [])
        self.assertEqual(admin.deleted_auth_users, [])

    def test_resend_smtp_550_rejection_releases_request(self):
        class MailProviderRejected(Exception):
            status_code = 500

        admin = FakeAdmin()
        admin.invite_user_by_email = lambda *_args, **_kwargs: (
            (_ for _ in ()).throw(MailProviderRejected(
                'gomail: could not send email 1: 550 "You can only send testing emails"'
            ))
        )
        admin.auth.admin.invite_user_by_email = admin.invite_user_by_email

        with self.assertRaisesRegex(RuntimeError, "SMTP 550"):
            _approve_request(
                admin, FakeSupabase(), request(), [], "https://pri.example.com"
            )

        row = admin.rows["user_access_requests"][0]
        self.assertEqual(row["status"], "pending")
        self.assertIn("SMTP 550", row["review_note"])
        self.assertEqual(admin.rows["profiles"], [])
        self.assertEqual(admin.rows["organization_members"], [])
        self.assertEqual(admin.rows["user_supermarket_access"], [])
        self.assertEqual(admin.deleted_auth_users, [])

    def test_non_mail_provider_500_remains_ambiguous(self):
        error = Exception("internal server error 550 unrelated")
        error.status_code = 500
        self.assertIsNone(_definitive_auth_email_delivery_rejection(error))

    def test_ambiguous_auth_5xx_keeps_request_locked(self):
        class AuthServerError(Exception):
            status_code = 503

        admin = FakeAdmin()
        admin.invite_user_by_email = lambda *_args, **_kwargs: (
            (_ for _ in ()).throw(AuthServerError("upstream unavailable"))
        )
        admin.auth.admin.invite_user_by_email = admin.invite_user_by_email

        with self.assertRaisesRegex(RuntimeError, "resultado de la invitación es ambiguo"):
            _approve_request(
                admin, FakeSupabase(), request(), [], "https://pri.example.com"
            )

        self.assertEqual(admin.rows["user_access_requests"][0]["status"], "processing")
        self.assertEqual(admin.rows["profiles"], [])
        self.assertEqual(admin.deleted_auth_users, [])

    def test_auth_408_409_and_425_are_not_treated_as_definitive(self):
        for status in (408, 409, 425, 500, 503):
            with self.subTest(status=status):
                error = Exception("ambiguous")
                error.status_code = status
                self.assertIsNone(_definitive_auth_rejection_status(error))

    def test_auth_4xx_is_definitive_except_ambiguous_statuses(self):
        error = Exception("rejected")
        error.status_code = 422
        self.assertEqual(_definitive_auth_rejection_status(error), 422)

    def test_approval_compensates_when_branch_access_insert_fails(self):
        admin = FakeAdmin()
        admin.fail_on_insert_table = "user_supermarket_access"

        with self.assertRaisesRegex(RuntimeError, "resultado de la invitación es ambiguo"):
            _approve_request(
                admin, FakeSupabase(), request(), [], "https://pri.example.com"
            )

        self.assertEqual(admin.invited_email, "staff@example.com")
        self.assertEqual(admin.rows["profiles"], [])
        self.assertEqual(admin.rows["organization_members"], [])
        self.assertEqual(admin.rows["user_supermarket_access"], [])
        self.assertEqual(admin.deleted_auth_users, ["new-auth-user-uuid"])

    def test_approval_surfaces_incomplete_compensation(self):
        admin = FakeAdmin()
        admin.fail_on_insert_table = "user_supermarket_access"
        admin.fail_on_delete_table = "profiles"

        with self.assertRaisesRegex(RuntimeError, "reversión quedó incompleta") as ctx:
            _approve_request(
                admin, FakeSupabase(), request(), [], "https://pri.example.com"
            )

        self.assertIn("profiles", str(ctx.exception))
        self.assertEqual(len(admin.rows["profiles"]), 1)
        self.assertEqual(admin.deleted_auth_users, ["new-auth-user-uuid"])

    def test_approval_refuses_non_pending_request_before_inviting(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "ya no está pendiente"):
            _approve_request(
                admin, FakeSupabase(), request(status="approved"), [],
                "https://pri.example.com"
            )
        self.assertIsNone(admin.invited_email)

    def test_approval_refuses_existing_auth_email(self):
        admin = FakeAdmin()
        existing = SimpleNamespace(email="STAFF@example.com")
        with self.assertRaisesRegex(ValueError, "Ya existe una cuenta"):
            _approve_request(
                admin, FakeSupabase(), request(), [existing],
                "https://pri.example.com"
            )
        self.assertIsNone(admin.invited_email)

    def test_approval_refuses_dict_shaped_existing_auth_email(self):
        admin = FakeAdmin()
        existing = {"email": "STAFF@example.com"}
        with self.assertRaisesRegex(ValueError, "Ya existe una cuenta"):
            _approve_request(
                admin, FakeSupabase(), request(), [existing],
                "https://pri.example.com"
            )
        self.assertEqual(admin.invitation_count, 0)
        self.assertIsNone(admin.invited_email)

    def test_rejection_records_reviewer_and_note_without_creating_account(self):
        admin = FakeAdmin()
        rejected = _reject_request(admin, FakeSupabase(), 31, "Datos incompletos")
        self.assertTrue(rejected)
        row = admin.rows["user_access_requests"][0]
        self.assertEqual(row["status"], "rejected")
        self.assertEqual(row["reviewed_by"], "reviewer-uuid")
        self.assertEqual(row["review_note"], "Datos incompletos")
        self.assertNotIn("processed_auth_user_id", row)
        self.assertEqual(admin.rows["profiles"], [])

    def test_rejection_requires_active_super_admin(self):
        with self.assertRaises(PermissionError):
            _reject_request(FakeAdmin(), FakeSupabase(role="manager"), 31)

    def test_admin_access_inbox_refuses_non_super_admin_before_service_role_reads(self):
        admin = FakeAdmin()
        errors = []

        render_admin_access_requests(
            admin=admin,
            supabase=FakeSupabase(role="manager"),
            auth_users=[],
            redirect_url="https://pri.example.com",
            show_error=lambda error, context: errors.append((error, context)),
        )

        self.assertEqual(admin.table_calls, [])
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0][0], PermissionError)

    def test_auth_invitation_user_id_supports_dict_and_object_responses(self):
        self.assertEqual(_auth_user_id({"user": {"id": "abc"}}), "abc")
        self.assertEqual(
            _auth_user_id(SimpleNamespace(user=SimpleNamespace(id="xyz"))), "xyz"
        )


if __name__ == "__main__":
    unittest.main()
