"""Regression tests for Supabase invite and recovery callback handling."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.login_view import _procesar_enlace_autenticacion


USER_ID = "user-123"


class FakeQueryParams(dict):
    pass


class FakeAuth:
    def __init__(self, authenticated_user_id=USER_ID):
        self.authenticated_user_id = authenticated_user_id
        self.calls = []

    def _response(self):
        return SimpleNamespace(
            user=SimpleNamespace(id=USER_ID, email="user@example.com")
        )

    def get_user(self):
        self.calls.append(("get_user", None))
        user = (
            SimpleNamespace(
                id=self.authenticated_user_id,
                email="user@example.com",
            )
            if self.authenticated_user_id
            else None
        )
        return SimpleNamespace(user=user)

    def verify_otp(self, payload):
        self.calls.append(("verify_otp", payload))
        return self._response()

    def set_session(self, access_token, refresh_token):
        self.calls.append(("set_session", (access_token, refresh_token)))
        return self._response()

    def exchange_code_for_session(self, code):
        self.calls.append(("exchange_code_for_session", code))
        return self._response()


class FakeSupabase:
    def __init__(self, authenticated_user_id=USER_ID):
        self.auth = FakeAuth(authenticated_user_id)


class LoginLinkFlowTests(unittest.TestCase):
    def _run_callback(self, params, authenticated_user_id=USER_ID, callback_tokens=None):
        state = {}
        query_params = FakeQueryParams(params)
        supabase = FakeSupabase(authenticated_user_id)

        with (
            patch("src.login_view.get_supabase_client", return_value=supabase),
            patch("src.login_view.get_supabase_recovery_client", return_value=supabase),
            patch("src.login_view.st.session_state", state),
            patch("src.login_view.st.query_params", query_params),
            patch("src.login_view.st.error"),
        ):
            result = _procesar_enlace_autenticacion(callback_tokens)

        return result, state, query_params, supabase

    def test_token_hash_invitation_binds_verified_identity_and_clears_url(self):
        result, state, query_params, supabase = self._run_callback({
            "token_hash": "one-time-hash",
            "type": "invite",
        })

        self.assertTrue(result)
        self.assertTrue(state["pri_auth_verified"])
        self.assertEqual(state["pri_auth_user_id"], USER_ID)
        self.assertEqual(state["pri_auth_type"], "invite")
        self.assertEqual(query_params, {})
        self.assertEqual(
            [name for name, _ in supabase.auth.calls],
            ["verify_otp", "get_user"],
        )

    def test_pkce_recovery_code_binds_verified_identity(self):
        result, state, query_params, supabase = self._run_callback({
            "code": "pkce-one-time-code",
        })

        self.assertTrue(result)
        self.assertTrue(state["pri_auth_verified"])
        self.assertEqual(state["pri_auth_user_id"], USER_ID)
        self.assertEqual(state["pri_auth_type"], "recovery")
        self.assertEqual(query_params, {})
        self.assertEqual(
            [name for name, _ in supabase.auth.calls],
            ["exchange_code_for_session", "get_user"],
        )

    def test_fragment_tokens_are_accepted_from_component_without_url_parameters(self):
        callback_tokens = {
            "access_token": "fragment-access",
            "refresh_token": "fragment-refresh",
            "type": "invite",
        }
        result, state, query_params, supabase = self._run_callback(
            {},
            callback_tokens=callback_tokens,
        )

        self.assertTrue(result)
        self.assertTrue(state["pri_auth_verified"])
        self.assertEqual(state["pri_auth_user_id"], USER_ID)
        self.assertEqual(state["pri_auth_type"], "invite")
        self.assertEqual(query_params, {})
        self.assertEqual(
            [name for name, _ in supabase.auth.calls],
            ["set_session", "get_user"],
        )
        self.assertEqual(
            supabase.auth.calls[0][1],
            ("fragment-access", "fragment-refresh"),
        )

    def test_component_callback_rejects_unsupported_auth_type(self):
        result, state, query_params, supabase = self._run_callback(
            {},
            callback_tokens={
                "access_token": "fragment-access",
                "refresh_token": "fragment-refresh",
                "type": "signup",
            },
        )

        self.assertFalse(result)
        self.assertNotIn("pri_auth_verified", state)
        self.assertEqual(supabase.auth.calls, [])

    def test_legacy_access_refresh_tokens_bind_verified_identity(self):
        result, state, query_params, supabase = self._run_callback({
            "pri_auth_access_token": "access",
            "pri_auth_refresh_token": "refresh",
            "pri_auth_type": "recovery",
        })

        self.assertTrue(result)
        self.assertTrue(state["pri_auth_verified"])
        self.assertEqual(state["pri_auth_user_id"], USER_ID)
        self.assertEqual(state["pri_auth_type"], "recovery")
        self.assertEqual(query_params, {})
        self.assertEqual(
            [name for name, _ in supabase.auth.calls],
            ["set_session", "get_user"],
        )

    def test_mismatched_live_identity_does_not_mark_link_verified(self):
        result, state, query_params, supabase = self._run_callback(
            {"token_hash": "one-time-hash", "type": "recovery"},
            authenticated_user_id="different-user",
        )

        self.assertTrue(result)  # The login view displays its validation error.
        self.assertNotIn("pri_auth_verified", state)
        self.assertNotIn("pri_auth_user_id", state)
        self.assertEqual(query_params["token_hash"], "one-time-hash")
        self.assertEqual(
            [name for name, _ in supabase.auth.calls],
            ["verify_otp", "get_user"],
        )


if __name__ == "__main__":
    unittest.main()
