"""Regression tests for Supabase Auth user response compatibility."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.super_admin import (
    _auth_user_field,
    completar_usuarios_auth_por_perfil,
    obtener_usuarios_auth,
)


class SuperAdminAuthDirectoryTests(unittest.TestCase):
    def test_list_users_accepts_direct_list_response(self):
        user = SimpleNamespace(id="user-1", email="owner@example.com")
        admin = Mock()
        admin.auth.admin.list_users.return_value = [user]

        result = obtener_usuarios_auth(admin)

        self.assertEqual(result, [user])
        self.assertEqual(_auth_user_field(result[0], "email"), "owner@example.com")

    def test_list_users_accepts_dict_response(self):
        user = {"id": "user-2", "email": "manager@example.com"}
        admin = Mock()
        admin.auth.admin.list_users.return_value = {"users": [user]}

        result = obtener_usuarios_auth(admin)

        self.assertEqual(result, [user])
        self.assertEqual(_auth_user_field(result[0], "id"), "user-2")

    def test_list_users_accepts_object_wrapper(self):
        user = SimpleNamespace(id="user-3", email="analyst@example.com")
        admin = Mock()
        admin.auth.admin.list_users.return_value = SimpleNamespace(users=[user])

        result = obtener_usuarios_auth(admin)

        self.assertEqual(result, [user])
        self.assertEqual(_auth_user_field(result[0], "email"), "analyst@example.com")


    def test_missing_list_entry_is_recovered_by_exact_user_id(self):
        user = SimpleNamespace(
            id="user-4",
            email="owner@example.com",
            email_confirmed_at="2026-12-01T10:00:00Z",
        )
        admin = Mock()
        admin.auth.admin.get_user_by_id.return_value = SimpleNamespace(user=user)

        result = completar_usuarios_auth_por_perfil(
            admin,
            [{"id": "user-4"}],
            [],
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(_auth_user_field(result[0], "email"), "owner@example.com")
        admin.auth.admin.get_user_by_id.assert_called_once_with("user-4")

    def test_fallback_accepts_direct_user_response(self):
        user = SimpleNamespace(id="user-5", email="manager@example.com")
        admin = Mock()
        admin.auth.admin.get_user_by_id.return_value = user

        result = completar_usuarios_auth_por_perfil(
            admin,
            [{"id": "user-5"}],
            [],
        )

        self.assertEqual(result, [user])

    def test_fallback_does_not_attach_a_different_user(self):
        other_user = SimpleNamespace(id="user-other", email="wrong@example.com")
        admin = Mock()
        admin.auth.admin.get_user_by_id.return_value = other_user

        result = completar_usuarios_auth_por_perfil(
            admin,
            [{"id": "user-6"}],
            [],
        )

        self.assertEqual(result, [])
        admin.auth.admin.get_user_by_id.assert_called_once_with("user-6")

    def test_fallback_keeps_directory_available_when_lookup_fails(self):
        admin = Mock()
        admin.auth.admin.get_user_by_id.side_effect = RuntimeError("Auth unavailable")

        result = completar_usuarios_auth_por_perfil(
            admin,
            [{"id": "user-7"}],
            [],
        )

        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()
