"""Tenant consent service tests; no live Supabase calls."""
import unittest
from unittest.mock import MagicMock

from src.pri_ai_core.consent import (
    CONSENT_NOTICE_VERSION,
    CONSENT_PROVIDER,
    PriAIConsentError,
    get_organization_processing_consents,
    require_active_organization_consents,
    set_organization_processing_consent,
)
from src.pri_ai_core.security import AuthorizationError


def owner_principal():
    return {
        "user_id": "owner-user",
        "organizations": [{"id": 11, "name": "Grupo David", "is_active": True}],
        "organization_roles": [{"organization_id": 11, "role_slug": "owner"}],
    }


class ConsentServiceTests(unittest.TestCase):
    def test_owner_can_create_organization_scoped_consent(self):
        supabase = MagicMock()
        set_organization_processing_consent(
            supabase, owner_principal(), 11, approved=True
        )
        supabase.table.assert_called_once_with("pri_ai_org_processing_consents")
        payload = supabase.table.return_value.upsert.call_args.args[0]
        self.assertEqual(payload["organization_id"], 11)
        self.assertEqual(payload["provider"], CONSENT_PROVIDER)
        self.assertEqual(payload["notice_version"], CONSENT_NOTICE_VERSION)
        self.assertEqual(payload["approved_by"], "owner-user")
        self.assertIsNone(payload["revoked_at"])

    def test_non_owner_cannot_approve_or_revoke(self):
        supabase = MagicMock()
        principal = owner_principal()
        principal["organization_roles"] = [{"organization_id": 11, "role_slug": "manager"}]
        with self.assertRaises(AuthorizationError):
            set_organization_processing_consent(supabase, principal, 11, approved=True)
        supabase.table.assert_not_called()

    def test_user_cannot_consent_for_another_organization(self):
        supabase = MagicMock()
        with self.assertRaises(AuthorizationError):
            set_organization_processing_consent(
                supabase, owner_principal(), 12, approved=True
            )
        supabase.table.assert_not_called()

    def test_consent_reads_only_visible_organization_ids(self):
        supabase = MagicMock()
        rows = [{
            "organization_id": 11,
            "provider": CONSENT_PROVIDER,
            "notice_version": CONSENT_NOTICE_VERSION,
            "approved_by": "owner-user",
            "approved_at": "2026-12-08T00:00:00Z",
            "revoked_at": None,
        }]
        supabase.table.return_value.select.return_value.in_.return_value.execute.return_value.data = rows
        result = get_organization_processing_consents(supabase, owner_principal())
        self.assertIn(11, result)
        requested = supabase.table.return_value.select.return_value.in_.call_args.args[1]
        self.assertEqual(requested, [11])

    def test_revoked_or_wrong_version_consent_is_not_active(self):
        supabase = MagicMock()
        rows = [
            {"organization_id": 11, "provider": CONSENT_PROVIDER,
             "notice_version": CONSENT_NOTICE_VERSION, "approved_at": "now",
             "revoked_at": "later"},
        ]
        supabase.table.return_value.select.return_value.in_.return_value.execute.return_value.data = rows
        with self.assertRaises(PriAIConsentError):
            require_active_organization_consents(supabase, [11])

    def test_missing_consent_table_fails_closed(self):
        supabase = MagicMock()
        supabase.table.return_value.select.return_value.in_.return_value.execute.side_effect = RuntimeError("missing")
        with self.assertRaises(PriAIConsentError):
            require_active_organization_consents(supabase, [11])


if __name__ == "__main__":
    unittest.main()
