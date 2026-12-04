"""Regression tests for row-level counts in rejected individual-sale tickets."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.imports import (
    _execute_import,
    _failed_row_count,
    _write_individual_sales,
    validate_import_row,
)


class IndividualTicketFailureCountTests(unittest.TestCase):
    def _records(self):
        return [
            {
                "row_number": 2,
                "values": {
                    "external_id": "T-100",
                    "sold_at": "2026-12-01T10:00:00-05:00",
                    "sku": "A-1",
                    "quantity": "1",
                    "unit_price": "2.00",
                    "discount": "0",
                },
            },
            {
                "row_number": 3,
                "values": {
                    "external_id": "T-100",
                    "sold_at": "2026-12-01T10:00:00-05:00",
                    "sku": "A-2",
                    "quantity": "2",
                    "unit_price": "3.00",
                    "discount": "0",
                },
            },
        ]

    def test_ticket_with_missing_sku_counts_every_line_as_failed(self):
        processed, errors = _write_individual_sales(
            Mock(), 72, 11, self._records(), {"a-1": 101}
        )

        self.assertEqual(processed, 0)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["rows_failed"], 2)
        self.assertEqual(_failed_row_count(errors), 2)

    def test_ticket_with_inconsistent_timestamps_counts_every_line(self):
        records = self._records()
        records[1]["values"]["sold_at"] = "2026-12-01T10:01:00-05:00"

        processed, errors = _write_individual_sales(
            Mock(), 72, 11, records, {"a-1": 101, "a-2": 102}
        )

        self.assertEqual(processed, 0)
        self.assertEqual(errors[0]["rows_failed"], 2)
        self.assertEqual(_failed_row_count(errors), 2)

    def test_atomic_rpc_failure_counts_every_ticket_line(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.side_effect = RuntimeError("database error")

        processed, errors = _write_individual_sales(
            supabase, 72, 11, self._records(), {"a-1": 101, "a-2": 102}
        )

        self.assertEqual(processed, 0)
        self.assertEqual(errors[0]["rows_failed"], 2)
        self.assertEqual(_failed_row_count(errors), 2)

    def test_daily_sales_requires_unambiguous_iso_business_date(self):
        valid = validate_import_row("daily_sales", {
            "sku": "A-1",
            "sale_date": "2026-12-01",
            "quantity_sold": "1",
            "total_amount": "2.00",
        })
        self.assertEqual(valid["sale_date"], "2026-12-01")

        for ambiguous in (
            "01/12/2026",
            "12/01/2026",
            "2026/12/01",
            "2026-1-2",
            "2026-W49-1",
            "2026-12-01x",
        ):
            with self.subTest(value=ambiguous):
                with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
                    validate_import_row("daily_sales", {
                        "sku": "A-1",
                        "sale_date": ambiguous,
                        "quantity_sold": "1",
                        "total_amount": "2.00",
                    })

    def test_recovery_keeps_completed_status_when_all_rows_were_saved(self):
        supabase = Mock()
        supabase.table.return_value.insert.return_value.select.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 79}
        )
        update_execute = (
            supabase.table.return_value.update.return_value
            .eq.return_value.eq.return_value.execute
        )
        update_execute.side_effect = [
            RuntimeError("final status update failed"),
            SimpleNamespace(data=None),
        ]
        records = [
            {"row_number": 2, "values": {"sku": "A-1"}},
            {"row_number": 3, "values": {"sku": "A-2"}},
        ]

        with patch("src.imports._load_products", return_value={"a-1": 101, "a-2": 102}), patch(
            "src.imports._write_records",
            return_value=(2, []),
        ), patch(
            "src.imports._reconcile_import_ledger",
            return_value={"committed": 2, "rejected": 0, "unknown": 0, "unresolved": 0},
        ):
            with self.assertRaisesRegex(RuntimeError, "No se pudo completar"):
                _execute_import(
                    supabase,
                    {"user_id": "test-user"},
                    11,
                    "inventory.csv",
                    "inventory",
                    records,
                    [],
                )

        recovery_payload = supabase.table.return_value.update.call_args_list[-1].args[0]
        self.assertEqual(recovery_payload["status"], "completed")
        self.assertEqual(recovery_payload["rows_processed"], 2)
        self.assertEqual(recovery_payload["rows_failed"], 0)

    def test_recovery_preserves_partial_status_after_some_rows_were_saved(self):
        supabase = Mock()
        supabase.table.return_value.insert.return_value.select.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 78}
        )
        update_execute = (
            supabase.table.return_value.update.return_value
            .eq.return_value.eq.return_value.execute
        )
        update_execute.side_effect = [
            RuntimeError("final status update failed"),
            SimpleNamespace(data=None),
        ]
        records = [
            {"row_number": 2, "values": {"sku": "A-1"}},
            {"row_number": 3, "values": {"sku": "A-2"}},
        ]

        with patch("src.imports._load_products", return_value={"a-1": 101, "a-2": 102}), patch(
            "src.imports._write_records",
            return_value=(1, [{"row": 3, "error": "row rejected"}]),
        ), patch("src.imports._record_import_row_outcomes", return_value=1), patch(
            "src.imports._reconcile_import_ledger",
            return_value={"committed": 1, "rejected": 1, "unknown": 0, "unresolved": 0},
        ):
            with self.assertRaisesRegex(RuntimeError, "No se pudo completar"):
                _execute_import(
                    supabase,
                    {"user_id": "test-user"},
                    11,
                    "inventory.csv",
                    "inventory",
                    records,
                    [],
                )

        recovery_payload = supabase.table.return_value.update.call_args_list[-1].args[0]
        self.assertEqual(recovery_payload["status"], "partial")
        self.assertEqual(recovery_payload["rows_processed"], 1)
        self.assertEqual(recovery_payload["rows_failed"], 1)

    def test_import_recovery_does_not_double_count_rejected_ticket_lines(self):
        supabase = Mock()
        supabase.table.return_value.insert.return_value.select.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 77}
        )
        update_execute = (
            supabase.table.return_value.update.return_value
            .eq.return_value.eq.return_value.execute
        )
        update_execute.side_effect = [
            RuntimeError("final status update failed"),
            SimpleNamespace(data=None),
        ]
        records = [
            {"row_number": 2, "values": {"external_id": "T-100", "sku": "A-1"}},
            {"row_number": 3, "values": {"external_id": "T-100", "sku": "A-2"}},
        ]

        with patch("src.imports._load_products", return_value={"a-1": 101, "a-2": 102}), patch(
            "src.imports._write_records",
            return_value=(0, [{
                "row": 2,
                "error": "Ticket completo rechazado",
                "rows_failed": 2,
            }]),
        ), patch("src.imports._record_import_row_outcomes", return_value=1), patch(
            "src.imports._reconcile_import_ledger",
            return_value={"committed": 0, "rejected": 2, "unknown": 0, "unresolved": 0},
        ):
            with self.assertRaisesRegex(RuntimeError, "No se pudo completar"):
                _execute_import(
                    supabase,
                    {"user_id": "test-user"},
                    11,
                    "sales.csv",
                    "individual_sales",
                    records,
                    [],
                )

        recovery_payload = supabase.table.return_value.update.call_args_list[-1].args[0]
        self.assertEqual(recovery_payload["status"], "failed")
        self.assertEqual(recovery_payload["rows_failed"], 2)

    def test_legacy_row_errors_still_count_as_one_each(self):
        self.assertEqual(
            _failed_row_count([
                {"row": 2, "error": "invalid"},
                {"row": 3, "error": "duplicate"},
            ]),
            2,
        )

    def test_mixed_row_and_ticket_errors_sum_actual_rejected_rows(self):
        self.assertEqual(
            _failed_row_count([
                {"row": 2, "error": "invalid"},
                {"row": 3, "error": "ticket rejected", "rows_failed": 4},
            ]),
            5,
        )


if __name__ == "__main__":
    unittest.main()
