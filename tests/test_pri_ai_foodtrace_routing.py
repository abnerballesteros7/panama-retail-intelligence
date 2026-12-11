"""Deterministic FoodTrace routing tests."""
import unittest
from unittest.mock import patch

from src.pri_ai_core import orchestrator


class FoodTraceRoutingTests(unittest.TestCase):
    def _request(self, message, branches=None, permissions=None):
        branches = branches or [{
            "id": 1, "name": "Sucursal Principal",
        }]
        permissions = permissions or {"1": ["inventory.read"]}
        return {
            "message": message,
            "context": {
                "branches": branches,
                "permissions": {"by_branch": permissions},
            },
        }

    def test_non_foodtrace_question_is_not_routed(self):
        self.assertIsNone(
            orchestrator._prepare_foodtrace_direct_call(
                object(), self._request("Analiza las ventas del mes.")
            )
        )

    @patch.object(orchestrator, "execute_tool")
    def test_lot_question_executes_inventory_tool_without_model_choice(self, execute):
        execute.return_value = {"ok": True, "tool": "get_foodtrace_lot_inventory"}
        result = orchestrator._prepare_foodtrace_direct_call(
            object(), self._request("Consulta el inventario por lote de FoodTrace.")
        )
        execute.assert_called_once_with(
            unittest.mock.ANY,
            "get_foodtrace_lot_inventory",
            {"branch_id": 1},
        )
        self.assertEqual(result["kind"], "tool")
        self.assertEqual(result["name"], "get_foodtrace_lot_inventory")

    @patch.object(orchestrator, "execute_tool")
    def test_comparison_takes_priority_over_expiry_words(self, execute):
        execute.return_value = {"ok": True}
        result = orchestrator._prepare_foodtrace_direct_call(
            object(),
            self._request(
                "Compara los dos lotes y sus fechas de caducidad y proveedores."
            ),
        )
        self.assertEqual(result["name"], "get_foodtrace_lot_inventory")
        self.assertEqual(result["arguments"], {"branch_id": 1})

    @patch.object(orchestrator, "execute_tool")
    def test_expiry_question_uses_thirty_day_expiry_tool(self, execute):
        execute.return_value = {"ok": True}
        result = orchestrator._prepare_foodtrace_direct_call(
            object(), self._request("¿Qué lotes vencen próximamente?")
        )
        self.assertEqual(result["name"], "get_foodtrace_expiring_lots")
        self.assertEqual(result["arguments"], {"branch_id": 1, "days_ahead": 30})

    def test_missing_inventory_permission_returns_real_scope_message(self):
        result = orchestrator._prepare_foodtrace_direct_call(
            object(),
            self._request(
                "Consulta los lotes de FoodTrace.",
                permissions={"1": ["sales.read"]},
            ),
        )
        self.assertEqual(result["kind"], "reply")
        self.assertIn("inventory.read", result["text"])

    def test_multiple_authorized_branches_asks_which_one(self):
        result = orchestrator._prepare_foodtrace_direct_call(
            object(),
            self._request(
                "Consulta los lotes.",
                branches=[
                    {"id": 1, "name": "Principal"},
                    {"id": 2, "name": "Depósito"},
                ],
                permissions={
                    "1": ["inventory.read"],
                    "2": ["inventory.read"],
                },
            ),
        )
        self.assertEqual(result["kind"], "reply")
        self.assertIn("Principal", result["text"])
        self.assertIn("Depósito", result["text"])


    def test_inventory_result_is_rendered_without_model_and_preserves_fractional_units(self):
        reply = orchestrator._format_foodtrace_direct_result({
            "kind": "tool",
            "name": "get_foodtrace_lot_inventory",
            "arguments": {"branch_id": 1},
            "result": {
                "ok": True,
                "result": {
                    "branch_id": 1,
                    "branch_name": "Sucursal Principal",
                    "lot_count": 1,
                    "positive_balance_lots": 1,
                    "lots": [{
                        "product": "Leche",
                        "lot_code": "L-001",
                        "balance": "2.500000",
                        "unit": "L",
                        "quality_status": "released",
                        "supplier": "Proveedor",
                        "expiry_date": "2027-01-01",
                    }],
                },
            },
        })
        self.assertIn("2.5 L", reply)
        self.assertIn("L-001", reply)
        self.assertIn("Proveedor", reply)

    def test_foodtrace_errors_are_reported_without_fabricated_rows(self):
        reply = orchestrator._format_foodtrace_direct_result({
            "kind": "tool",
            "name": "get_foodtrace_lot_inventory",
            "result": {"error": "No tienes acceso a esa sucursal."},
        })
        self.assertIn("No pude completar", reply)
        self.assertIn("No tienes acceso", reply)
        self.assertNotIn("| Producto |", reply)


    @patch.object(orchestrator, "_prepare_foodtrace_direct_call")
    @patch.object(orchestrator, "prepare_assistant_request")
    def test_foodtrace_turn_bypasses_qwen_and_external_approval(self, prepare, route):
        prepare.return_value = {
            "identity": {"user_id": "test", "platform_role": "owner", "role_label": "Owner"},
            "context": {"branches": [], "permissions": {"by_branch": {}}},
            "tools_enabled": True,
        }
        route.return_value = {
            "kind": "tool",
            "name": "get_foodtrace_lot_inventory",
            "arguments": {"branch_id": 1},
            "result": {
                "ok": True,
                "result": {
                    "branch_id": 1,
                    "branch_name": "Sucursal Principal",
                    "lot_count": 0,
                    "positive_balance_lots": 0,
                    "lots": [],
                },
            },
        }
        result = orchestrator.run_cognitive_turn(
            supabase=object(),
            user_message="Consulta inventario por lote.",
            external_data_processing_approved=False,
            api_key=None,
            base_url=None,
        )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["execution_engine"], "pri_core_foodtrace")
        self.assertIn("No hay lotes registrados", result["reply"])



    def test_quality_status_question_returns_explanation_without_inventory_query(self):
        with patch.object(orchestrator, "execute_tool") as execute:
            result = orchestrator._prepare_foodtrace_direct_call(
                object(), self._request("¿Qué significa que un lote tenga estado de calidad released?")
            )
        execute.assert_not_called()
        self.assertEqual(result["kind"], "reply")
        self.assertIn("liberado", result["text"])
        self.assertIn("no demuestra", result["text"])

    def test_lot_balance_question_explains_movement_sum_without_inventory_query(self):
        with patch.object(orchestrator, "execute_tool") as execute:
            result = orchestrator._prepare_foodtrace_direct_call(
                object(), self._request("Explícame cómo se calcula el saldo de un lote.")
            )
        execute.assert_not_called()
        self.assertEqual(result["kind"], "reply")
        self.assertIn("quantity_delta", result["text"])
        self.assertIn("movimientos", result["text"])

    @patch.object(orchestrator, "execute_tool")
    def test_comparison_with_quality_fields_still_uses_inventory(self, execute):
        execute.return_value = {"ok": True}
        result = orchestrator._prepare_foodtrace_direct_call(
            object(),
            self._request("Compara los lotes e indica cantidades, estado de calidad, proveedores y caducidad."),
        )
        self.assertEqual(result["name"], "get_foodtrace_lot_inventory")



if __name__ == "__main__":
    unittest.main()
