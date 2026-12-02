"""Fail-closed authorization tests for the privileged Super Admin UI."""
import unittest
from unittest.mock import patch

from src.super_admin import _has_verified_super_admin_session


class SuperAdminUiAuthorizationTests(unittest.TestCase):
    def test_invalid_or_expired_session_is_denied(self):
        with patch("src.super_admin.validate_session", return_value=False), patch(
            "src.super_admin.st.session_state", {"profile": {"role": "super_admin", "is_active": True}}
        ):
            self.assertFalse(_has_verified_super_admin_session(object()))

    def test_non_super_admin_role_is_denied_even_with_valid_session(self):
        with patch("src.super_admin.validate_session", return_value=True), patch(
            "src.super_admin.st.session_state", {"profile": {"role": "owner", "is_active": True}}
        ):
            self.assertFalse(_has_verified_super_admin_session(object()))

    def test_inactive_super_admin_is_denied(self):
        with patch("src.super_admin.validate_session", return_value=True), patch(
            "src.super_admin.st.session_state", {"profile": {"role": "super_admin", "is_active": False}}
        ):
            self.assertFalse(_has_verified_super_admin_session(object()))

    def test_active_verified_super_admin_is_allowed(self):
        with patch("src.super_admin.validate_session", return_value=True), patch(
            "src.super_admin.st.session_state", {"profile": {"role": "super_admin", "is_active": True}}
        ):
            self.assertTrue(_has_verified_super_admin_session(object()))


if __name__ == "__main__":
    unittest.main()
