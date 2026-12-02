"""UI authorization regression tests for operational evidence actions."""

import unittest
from unittest.mock import Mock, patch

from src import operational_evidence


class OperationalEvidenceUiAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.supabase = Mock()
        self.principal = {"user_id": "manager-1", "is_super_admin": False}
        self.branch = {"id": 11, "organization_id": 6}

    def test_calendar_upload_stops_before_rendering_or_database_access_without_submit(self):
        with patch(
            "src.operational_evidence.has_permission", return_value=False
        ), patch("src.operational_evidence.st.info") as info:
            operational_evidence._render_calendar_upload(
                self.supabase, self.principal, self.branch
            )

        info.assert_called_once()
        self.supabase.table.assert_not_called()
        self.supabase.rpc.assert_not_called()

    def test_review_controls_do_not_access_database_without_review_permission(self):
        batch = {
            "id": 101,
            "submitted_by": "another-user",
            "status": "pending",
        }
        with patch(
            "src.operational_evidence.has_permission", return_value=False
        ):
            operational_evidence._render_review_controls(
                self.supabase, self.principal, 11, batch
            )

        self.supabase.table.assert_not_called()
        self.supabase.rpc.assert_not_called()

    def test_submitter_cannot_open_review_action_for_own_pending_batch(self):
        principal = {**self.principal, "user_id": "manager-1"}
        batch = {
            "id": 101,
            "submitted_by": "manager-1",
            "status": "pending",
        }
        with patch(
            "src.operational_evidence.has_permission", return_value=True
        ), patch("src.operational_evidence.st.info") as info:
            operational_evidence._render_review_controls(
                self.supabase, principal, 11, batch
            )

        info.assert_called_once()
        self.supabase.table.assert_not_called()
        self.supabase.rpc.assert_not_called()


if __name__ == "__main__":
    unittest.main()
