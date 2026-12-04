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
        self.assertNotIn("error", str(payload))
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


if __name__ == "__main__":
    unittest.main()
