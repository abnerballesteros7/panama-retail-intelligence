"""Regression tests for CAPTCHA-protected password recovery requests."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import src.login_view as login_view
from src.login_view import _request_password_recovery


class PasswordRecoveryCaptchaTests(unittest.TestCase):
    def setUp(self):
        self.supabase = Mock()

    def test_password_recovery_requires_captcha_token(self):
        with self.assertRaisesRegex(ValueError, "verificación de seguridad"):
            _request_password_recovery(
                self.supabase,
                "user@example.com",
                "",
            )

        self.supabase.auth.reset_password_for_email.assert_not_called()

    def test_turnstile_reset_counter_advances_after_auth_attempt(self):
        session_state = {"pri_turnstile_reset": 2}
        fake_streamlit = SimpleNamespace(session_state=session_state)

        with patch.object(login_view, "st", fake_streamlit):
            login_view._reset_turnstile_after_attempt()

        self.assertEqual(session_state["pri_turnstile_reset"], 3)

    def test_password_recovery_forwards_captcha_token_to_supabase(self):
        with patch.object(
            login_view, "_obtener_url_pri", return_value="https://example.com/reset"
        ):
            _request_password_recovery(
                self.supabase,
                "user@example.com",
                "turnstile-token",
            )

        self.supabase.auth.reset_password_for_email.assert_called_once_with(
            "user@example.com",
            options={
                "captcha_token": "turnstile-token",
                "redirect_to": "https://example.com/reset",
            },
        )


if __name__ == "__main__":
    unittest.main()
