"""Unit tests for durable CSV import row outcome persistence."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.imports import _record_import_row_outcomes


class DurableImportRowOutcomeTests(unittest.TestCase):
    def test_batches_sanitized_validation_rejection_and_unknown_rows(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(data={
            "accepted": True,
            "recorded": 5,
            "preserved_terminal": 0,
        })

        count = _record_import_row_outcomes(
            supabase,
            72,
            11,
            [
                {"row": 3, "error": "raw validation details must not be persisted"},
                {"row": 0, "source_rows": [4, 5], "rows_failed": 2, "error": "ticket blocked"},
            ],
            [
                {"row": 6, "source_rows": [6, 7], "outcome_unknown": True,
                 "error": "network exception text must not be persisted"},
            ],
        )

        self.assertEqual(count, 5)
        name, args = supabase.rpc.call_args.args
        self.assertEqual(name, "pri_record_import_row_outcomes")
        self.assertEqual(args["p_import_id"], 72)
        self.assertEqual(args["p_supermarket_id"], 11)
        payload = args["p_outcomes"]
        self.assertEqual([item["source_row_number"] for item in payload], [3, 4, 5, 6, 7])
        self.assertEqual(payload[0]["status"], "rejected")
        self.assertEqual(payload[0]["error_code"], "VALIDATION_ERROR")
        self.assertEqual(payload[-1]["status"], "unknown")
        self.assertEqual(payload[-1]["error_code"], "UNKNOWN_RPC_OUTCOME")
        self.assertNotIn("raw validation details", str(payload))

    def test_unknown_outcome_takes_precedence_for_duplicate_row_number(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(data={
            "accepted": True, "recorded": 1, "preserved_terminal": 0,
        })
        _record_import_row_outcomes(
            supabase, 72, 11,
            [{"row": 8, "error": "validation"}],
            [{"row": 8, "outcome_unknown": True, "error": "timeout"}],
        )
        payload = supabase.rpc.call_args.args[1]["p_outcomes"]
        self.assertEqual(payload, [{
            "source_row_number": 8,
            "status": "unknown",
            "error_code": "UNKNOWN_RPC_OUTCOME",
        }])

    def test_skips_aggregate_errors_without_source_row_numbers(self):
        supabase = Mock()
        self.assertEqual(
            _record_import_row_outcomes(
                supabase, 72, 11,
                [{"row": 0, "rows_failed": 3, "error": "aggregate only"}],
                [],
            ),
            0,
        )
        supabase.rpc.assert_not_called()

    def test_rejects_unconfirmed_rpc_response(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(data={
            "accepted": True, "recorded": 0, "preserved_terminal": 0,
        })
        with self.assertRaisesRegex(RuntimeError, "no confirmó todos"):
            _record_import_row_outcomes(
                supabase, 72, 11, [{"row": 2, "error": "invalid"}], []
            )

    def test_propagates_rpc_failure(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.side_effect = OSError("network unavailable")
        with self.assertRaises(OSError):
            _record_import_row_outcomes(
                supabase, 72, 11, [{"row": 2, "error": "invalid"}], []
            )



class _LedgerQuery:
    def __init__(self, rows):
        self.rows = rows
        self.start = 0
        self.end = len(rows)

    def select(self, *_args):
        return self

    def eq(self, field, value):
        self.rows = [row for row in self.rows if row.get(field) == value]
        return self

    def order(self, *_args):
        return self

    def range(self, start, end):
        self.start, self.end = start, end + 1
        return self

    def execute(self):
        return SimpleNamespace(data=self.rows[self.start:self.end])


class _LedgerClient:
    def __init__(self, rows):
        self.rows = rows

    def table(self, _name):
        return _LedgerQuery(list(self.rows))


class ImportLedgerReconciliationTests(unittest.TestCase):
    def test_counters_come_from_committed_and_rejected_ledger_rows(self):
        from src.imports import _reconcile_import_ledger

        client = _LedgerClient([
            {"import_id": 9, "supermarket_id": 11, "source_row_number": 2, "status": "committed", "target_table": "products", "target_record_id": 51},
            {"import_id": 9, "supermarket_id": 11, "source_row_number": 3, "status": "rejected", "target_table": None, "target_record_id": None},
            {"import_id": 9, "supermarket_id": 11, "source_row_number": 4, "status": "committed", "target_table": "products", "target_record_id": 52},
        ])
        result = _reconcile_import_ledger(client, 9, 11, "products", [2, 3, 4])
        self.assertEqual(result, {"committed": 2, "rejected": 1, "unknown": 0, "unresolved": 0})

    def test_unknown_and_missing_rows_remain_unresolved(self):
        from src.imports import _reconcile_import_ledger

        client = _LedgerClient([
            {"import_id": 9, "supermarket_id": 11, "source_row_number": 2, "status": "unknown", "target_table": None, "target_record_id": None},
            {"import_id": 9, "supermarket_id": 11, "source_row_number": 3, "status": "processing", "target_table": None, "target_record_id": None},
        ])
        result = _reconcile_import_ledger(client, 9, 11, "daily_sales", [2, 3, 4])
        self.assertEqual(result, {"committed": 0, "rejected": 0, "unknown": 1, "unresolved": 2})

    def test_committed_row_with_wrong_target_is_not_counted(self):
        from src.imports import _reconcile_import_ledger

        client = _LedgerClient([
            {"import_id": 9, "supermarket_id": 11, "source_row_number": 2, "status": "committed", "target_table": "sales", "target_record_id": 51},
        ])
        result = _reconcile_import_ledger(client, 9, 11, "products", [2])
        self.assertEqual(result["committed"], 0)
        self.assertEqual(result["unresolved"], 1)

    def test_collects_ticket_and_validation_source_rows(self):
        from src.imports import _expected_import_source_rows

        rows = _expected_import_source_rows(
            [{"row_number": 2}, {"row_number": 5}],
            [{"row": 3}, {"row": 0, "source_rows": [6, 7]}],
        )
        self.assertEqual(rows, [2, 3, 5, 6, 7])


if __name__ == "__main__":
    unittest.main()
