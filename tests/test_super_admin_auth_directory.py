"""Regression tests for Supabase Auth user response compatibility."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.super_admin import _auth_user_field, obtener_usuarios_auth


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


if __name__ == "__main__":
    unittest.main()
