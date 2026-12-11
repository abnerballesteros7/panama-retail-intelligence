"""Tests for organization module entitlement resolution."""
import unittest
from unittest.mock import Mock

from src.module_entitlements import (
    ModuleEntitlementError,
    load_organization_modules,
    modules_enabled_for_scope,
)


class ModuleEntitlementTests(unittest.TestCase):
    def test_loads_only_explicitly_enabled_known_modules(self):
        response = Mock(data=[
            {"organization_id": 10, "module_key": "retail_core", "is_enabled": True},
            {"organization_id": 10, "module_key": "foodtrace", "is_enabled": False},
            {"organization_id": 10, "module_key": "pri_intelligence", "is_enabled": True},
        ])
        query = Mock()
        query.select.return_value = query
        query.in_.return_value = query
        query.execute.return_value = response
        client = Mock()
        client.table.return_value = query

        result = load_organization_modules(client, [10])

        self.assertEqual(result, {"10": {"retail_core", "pri_intelligence"}})

    def test_missing_rows_fail_closed(self):
        response = Mock(data=[])
        query = Mock()
        query.select.return_value = query
        query.in_.return_value = query
        query.execute.return_value = response
        client = Mock()
        client.table.return_value = query

        self.assertEqual(load_organization_modules(client, [10]), {"10": set()})

    def test_query_failure_raises(self):
        client = Mock()
        client.table.side_effect = RuntimeError("offline")
        with self.assertRaises(ModuleEntitlementError):
            load_organization_modules(client, [10])

    def test_unknown_module_key_raises(self):
        response = Mock(data=[
            {"organization_id": 10, "module_key": "unknown", "is_enabled": True},
        ])
        query = Mock()
        query.select.return_value = query
        query.in_.return_value = query
        query.execute.return_value = response
        client = Mock()
        client.table.return_value = query

        with self.assertRaises(ModuleEntitlementError):
            load_organization_modules(client, [10])

    def test_scope_requires_module_enabled_for_every_organization(self):
        enabled = {
            "10": {"retail_core", "foodtrace"},
            "11": {"retail_core"},
        }
        self.assertEqual(
            modules_enabled_for_scope(enabled, [10, 11]),
            {"retail_core"},
        )

    def test_empty_scope_exposes_no_modules(self):
        self.assertEqual(modules_enabled_for_scope({}, []), set())


if __name__ == "__main__":
    unittest.main()
