"""Tests for the service-role client credential boundary."""
import unittest
from unittest.mock import patch

from src.supabase_client import get_supabase_admin_client


class SupabaseAdminClientBoundaryTests(unittest.TestCase):
    def test_owner_cannot_reuse_cached_service_role_client(self):
        cached_admin = object()
        state = {
            "profile": {"role": "owner", "is_active": True},
            "supabase_client": object(),
            "supabase_admin_client": cached_admin,
        }
        with patch("src.supabase_client.st.session_state", state), patch(
            "src.auth.validate_session", return_value=True
        ):
            with self.assertRaises(PermissionError):
                get_supabase_admin_client()

        self.assertNotIn("supabase_admin_client", state)

    def test_inactive_super_admin_cannot_create_service_role_client(self):
        state = {
            "profile": {"role": "super_admin", "is_active": False},
            "supabase_client": object(),
        }
        with patch("src.supabase_client.st.session_state", state), patch(
            "src.auth.validate_session", return_value=True
        ), patch("src.supabase_client.create_client") as create_client:
            with self.assertRaises(PermissionError):
                get_supabase_admin_client()

        create_client.assert_not_called()
        self.assertNotIn("supabase_admin_client", state)

    def test_stale_super_admin_cache_is_rejected_after_live_role_downgrade(self):
        cached_admin = object()
        state = {
            "profile": {"role": "super_admin", "is_active": True},
            "supabase_client": object(),
            "supabase_admin_client": cached_admin,
        }

        def downgrade_live_profile(_supabase):
            state["profile"] = {"role": "owner", "is_active": True}
            return True

        with patch("src.supabase_client.st.session_state", state), patch(
            "src.auth.validate_session", side_effect=downgrade_live_profile
        ):
            with self.assertRaises(PermissionError):
                get_supabase_admin_client()

        self.assertNotIn("supabase_admin_client", state)

    def test_active_verified_super_admin_can_reuse_admin_client(self):
        cached_admin = object()
        state = {
            "profile": {"role": "super_admin", "is_active": True},
            "supabase_client": object(),
            "supabase_admin_client": cached_admin,
        }
        with patch("src.supabase_client.st.session_state", state), patch(
            "src.auth.validate_session", return_value=True
        ):
            self.assertIs(get_supabase_admin_client(), cached_admin)


if __name__ == "__main__":
    unittest.main()
