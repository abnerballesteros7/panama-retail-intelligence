"""Unit tests for Super Admin nomination helpers."""
import unittest
from types import SimpleNamespace

from src.super_admin_nominations import _find_auth_user
from src.user_access_requests import _auth_user_id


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


if __name__ == "__main__":
    unittest.main()
