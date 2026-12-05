"""Regression tests for CAPTCHA-protected password recovery requests."""

import unittest
from unittest.mock import Mock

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

    def test_password_recovery_forwards_captcha_token_to_supabase(self):
        _request_password_recovery(
            self.supabase,
            "user@example.com",
            "turnstile-token",
        )

        self.supabase.auth.reset_password_for_email.assert_called_once_with(
            "user@example.com",
            options={"captcha_token": "turnstile-token"},
        )


if __name__ == "__main__":
    unittest.main()
