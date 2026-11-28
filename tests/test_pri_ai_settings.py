"""Offline tests for persistent global PRI AI model settings."""
import unittest
from unittest.mock import Mock

from src.pri_ai_core.security import AuthorizationError
from src.pri_ai_core.settings import (
    AVAILABLE_GEMINI_MODELS,
    PriAISettingsError,
    get_global_model_settings,
    set_global_model,
)


class PriAISettingsTests(unittest.TestCase):
    def setUp(self):
        self.supabase = Mock()
        self.table = self.supabase.table.return_value
        self.query = self.table.select.return_value
        self.query.eq.return_value = self.query
        self.query.single.return_value = self.query
        self.query.execute.return_value.data = {"model": "gemini-3.8-flash"}

    def test_reads_the_single_global_model_setting(self):
        result = get_global_model_settings(self.supabase)
        self.assertEqual(result, {"model": "gemini-3.8-flash"})
        self.supabase.table.assert_called_once_with("pri_ai_settings")
        self.table.select.assert_called_once_with("model")
        self.query.eq.assert_called_once_with("id", 1)

    def test_rejects_a_model_outside_the_allowlist(self):
        self.query.execute.return_value.data = {"model": "unregistered-model"}
        with self.assertRaises(PriAISettingsError):
            get_global_model_settings(self.supabase)

    def test_database_read_failure_fails_closed(self):
        self.query.execute.side_effect = RuntimeError("database unavailable")
        with self.assertRaises(PriAISettingsError):
            get_global_model_settings(self.supabase)

    def test_only_super_admin_can_update_the_global_model(self):
        principal = {"is_super_admin": False, "user_id": "user-1"}
        with self.assertRaises(AuthorizationError):
            set_global_model(self.supabase, principal, AVAILABLE_GEMINI_MODELS[1])
        self.supabase.table.assert_not_called()

    def test_super_admin_update_is_scoped_to_the_singleton_row(self):
        principal = {"is_super_admin": True, "user_id": "admin-1"}
        update = self.table.update.return_value
        update.eq.return_value = update
        update.select.return_value = update
        update.execute.return_value.data = [{"id": 1, "model": "gemini-3.5-flash-lite"}]

        set_global_model(
            self.supabase,
            principal,
            "gemini-3.5-flash-lite",
        )

        self.supabase.table.assert_called_once_with("pri_ai_settings")
        self.table.update.assert_called_once_with({
            "model": "gemini-3.5-flash-lite",
            "updated_by": "admin-1",
        })
        update.eq.assert_called_once_with("id", 1)
        update.select.assert_called_once_with("id, model")

    def test_super_admin_cannot_select_unregistered_model(self):
        principal = {"is_super_admin": True, "user_id": "admin-1"}
        with self.assertRaises(PriAISettingsError):
            set_global_model(self.supabase, principal, "openai-gpt")
        self.supabase.table.assert_not_called()


if __name__ == "__main__":
    unittest.main()
