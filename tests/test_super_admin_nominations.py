"""Unit tests for Super Admin nomination helpers."""
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src.super_admin_nominations import (
    _approve_super_admin_nomination,
    _find_auth_user,
)
from src.user_access_requests import _auth_user_id


def _rpc_result(value=True):
    return SimpleNamespace(execute=lambda: SimpleNamespace(data=value))


class SuperAdminNominationHelperTests(unittest.TestCase):
    def test_find_existing_auth_user_is_case_insensitive(self):
        users = [
            {"id": "user-1", "email": "someone@example.com"},
            {"id": "user-2", "email": "Candidate@Example.com"},
        ]
        self.assertEqual(
            _find_auth_user(users, "candidate@example.com"),
            users[1],
        )

    def test_find_auth_user_returns_none_for_new_candidate(self):
        self.assertIsNone(
            _find_auth_user([{"id": "user-1", "email": "a@example.com"}],
                            "new@example.com")
        )

    def test_auth_user_id_supports_supabase_response_object(self):
        response = SimpleNamespace(user=SimpleNamespace(id="auth-123"))
        self.assertEqual(_auth_user_id(response), "auth-123")

    def test_auth_user_id_supports_supabase_response_dict(self):
        self.assertEqual(
            _auth_user_id({"user": {"id": "auth-456"}}),
            "auth-456",
        )


    @patch("src.super_admin_nominations._reviewer_id", return_value="reviewer-1")
    def test_existing_active_account_is_promoted_via_atomic_finalizer(self, _reviewer):
        admin = MagicMock()
        admin.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [
            {"id": "candidate-1", "role": "employee", "is_active": True}
        ]
        admin.rpc.side_effect = [_rpc_result(True), _rpc_result(True)]
        candidate = {"id": "candidate-1", "email": "candidate@example.com"}

        result = _approve_super_admin_nomination(
            admin, MagicMock(),
            {"id": 12, "status": "pending", "email": "candidate@example.com", "full_name": "Candidate"},
            [candidate], "https://example.test/",
        )

        self.assertEqual(result, "candidate-1")
        self.assertEqual(admin.rpc.call_count, 2)
        self.assertEqual(admin.rpc.call_args_list[1][0][1]["p_create_profile"], False)
        admin.auth.admin.invite_user_by_email.assert_not_called()

    @patch("src.super_admin_nominations._reviewer_id", return_value="reviewer-1")
    def test_new_candidate_is_invited_then_finalized_atomically(self, _reviewer):
        admin = MagicMock()
        admin.rpc.side_effect = [SimpleNamespace(data=True), SimpleNamespace(data=True)]
        admin.auth.admin.invite_user_by_email.return_value = SimpleNamespace(user=SimpleNamespace(id="candidate-new"))

        result = _approve_super_admin_nomination(
            admin, MagicMock(),
            {"id": 13, "status": "pending", "email": "new@example.com", "full_name": "New Candidate"},
            [], "https://example.test/",
        )

        self.assertEqual(result, "candidate-new")
        admin.auth.admin.invite_user_by_email.assert_called_once()
        self.assertTrue(admin.rpc.call_args_list[1].args[1]["p_create_profile"])

    @patch("src.super_admin_nominations._reviewer_id", return_value="reviewer-1")
    def test_failed_atomic_claim_does_not_invite_candidate(self, _reviewer):
        admin = MagicMock()
        admin.rpc.return_value = _rpc_result(False)
        with self.assertRaisesRegex(ValueError, "ya fue reclamada"):
            _approve_super_admin_nomination(
                admin, MagicMock(),
                {"id": 14, "status": "pending", "email": "new@example.com", "full_name": "New Candidate"},
                [], "https://example.test/",
            )
        admin.auth.admin.invite_user_by_email.assert_not_called()

if __name__ == "__main__":
    unittest.main()
