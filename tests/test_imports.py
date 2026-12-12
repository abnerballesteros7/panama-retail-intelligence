"""Offline tests for PRI CSV import parsing and validation."""
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pandas as pd

from src.imports import (
    _execute_import,
    _failed_row_count,
    _import_status,
    _load_products,
    _load_product_barcodes,
    _deduplicate_valid_rows,
    _write_records,
    _write_individual_sales,
    _write_daily_sales_with_provenance,
    _write_products_with_provenance,
    _write_inventory_with_provenance,
    _write_prices_with_provenance,
    _supports_import_provenance,
    _has_valid_coverage_selection,
    _duplicate_import_result,
    _build_recovery_candidates,
    _recovery_eligible_imports,
    _supports_csv_recovery,
    recover_csv_import,
    _reconcile_rpc_outcome,
    normalize_headers,
    _parse_import_upload,
    parse_csv_bytes,
    validate_dataframe,
    validate_import_row,
)


class ImportProvenanceReadinessTests(unittest.TestCase):
    def _client(self, rpc_error):
        supabase = Mock()
        (
            supabase.table.return_value.select.return_value
            .limit.return_value.execute
        ).return_value = SimpleNamespace(data=[])
        supabase.rpc.return_value.execute.side_effect = rpc_error
        return supabase

    def test_each_import_type_requires_a_reachable_public_rpc(self):
        import_types = (
            "products", "daily_sales", "inventory", "prices", "individual_sales"
        )
        for import_type in import_types:
            with self.subTest(import_type=import_type):
                error = RuntimeError("Invalid import payload")
                error.code = "22023"
                supabase = self._client(error)
                self.assertTrue(_supports_import_provenance(supabase, import_type))
                expected_names = [{
                    "products": "pri_import_product_with_provenance",
                    "daily_sales": "pri_import_daily_sales_observation",
                    "inventory": "pri_import_inventory_snapshot",
                    "prices": "pri_import_price_with_provenance",
                    "individual_sales": "pri_import_sale_with_provenance",
                }[import_type]]
                if import_type == "inventory":
                    expected_names.append("pri_capture_csv_inventory_baseline")
                self.assertEqual(
                    [call.args[0] for call in supabase.rpc.call_args_list],
                    expected_names,
                )

    def test_missing_public_rpc_fails_closed(self):
        error = RuntimeError("PGRST202: function not found")
        error.code = "PGRST202"
        supabase = self._client(error)
        self.assertFalse(_supports_import_provenance(supabase, "inventory"))

    def test_missing_row_ledger_fails_closed_without_calling_rpc(self):
        supabase = Mock()
        (
            supabase.table.return_value.select.return_value
            .limit.return_value.execute
        ).side_effect = RuntimeError("42P01: relation csv_import_rows does not exist")
        self.assertFalse(_supports_import_provenance(supabase, "products"))
        supabase.rpc.assert_not_called()

    def test_unknown_import_type_fails_closed(self):
        supabase = Mock()
        self.assertFalse(_supports_import_provenance(supabase, "unknown"))
        supabase.table.assert_not_called()
        supabase.rpc.assert_not_called()


class ImportStatusTests(unittest.TestCase):
    def test_import_status_distinguishes_complete_partial_and_failed(self):
        self.assertEqual(_import_status(5, 0), "completed")
        self.assertEqual(_import_status(5, 2), "partial")
        self.assertEqual(_import_status(0, 2), "failed")
        self.assertEqual(_import_status(0, 0), "completed")


class ProductBarcodeUniquenessTests(unittest.TestCase):
    def test_product_rows_reject_duplicate_barcodes_case_and_whitespace_insensitive(self):
        valid = [
            {"row_number": 2, "values": {"name": "A", "sku": "A-1", "barcode": " 0123 456 "}},
            {"row_number": 3, "values": {"name": "B", "sku": "B-1", "barcode": "0123456"}},
            {"row_number": 4, "values": {"name": "C", "sku": "C-1", "barcode": None}},
        ]
        unique, errors = _deduplicate_valid_rows("products", valid)
        self.assertEqual([row["row_number"] for row in unique], [2, 4])
        self.assertEqual(errors[0]["row"], 3)
        self.assertIn("Código de barras duplicado", errors[0]["error"])

    def test_empty_barcodes_remain_allowed_for_multiple_products(self):
        valid = [
            {"row_number": 2, "values": {"name": "A", "sku": "A-1", "barcode": None}},
            {"row_number": 3, "values": {"name": "B", "sku": "B-1", "barcode": ""}},
        ]
        unique, errors = _deduplicate_valid_rows("products", valid)
        self.assertEqual(len(unique), 2)
        self.assertEqual(errors, [])

    def test_load_product_barcodes_is_branch_scoped_and_normalized(self):
        supabase = Mock()
        (
            supabase.table.return_value.select.return_value.eq.return_value
            .order.return_value.range.return_value.execute
        ).return_value = SimpleNamespace(data=[
            {"id": 1, "barcode": " 0123 456 "},
            {"id": 2, "barcode": None},
            {"id": 3, "barcode": "ABC-9"},
        ])
        self.assertEqual(_load_product_barcodes(supabase, 11), {"0123456", "abc-9"})
        supabase.table.assert_called_once_with("products")
        supabase.table.return_value.select.assert_called_once_with("id, barcode")
        supabase.table.return_value.select.return_value.eq.assert_called_once_with(
            "supermarket_id", 11
        )


class ProductSkuResolutionTests(unittest.TestCase):
    def test_load_products_rejects_case_insensitive_sku_collisions(self):
        supabase = Mock()
        (
            supabase.table.return_value.select.return_value.eq.return_value
            .order.return_value.range.return_value.execute
        ).return_value = SimpleNamespace(data=[
            {"id": 10, "sku": "ABC-1"},
            {"id": 11, "sku": "abc-1"},
        ])

        with self.assertRaisesRegex(ValueError, "SKU ambiguos"):
            _load_products(supabase, 11)

    def test_product_import_rejects_existing_sku_case_variant(self):
        supabase = Mock()
        records = [{
            "row_number": 4,
            "values": {"name": "Producto duplicado", "sku": "abc-1"},
        }]

        processed, errors = _write_records(
            supabase, "products", 11, records, {"abc-1": 10}, import_id=72
        )

        self.assertEqual(processed, 0)
        self.assertEqual(errors[0]["row"], 4)
        self.assertIn("mayúsculas/minúsculas", errors[0]["error"])
        supabase.table.assert_not_called()


class ImportHeaderTests(unittest.TestCase):
    def test_normalizes_spanish_headers(self):
        self.assertEqual(
            normalize_headers(["Código", "Nombre del producto", "Categoría"]),
            ["sku", "name", "category"],
        )

    def test_normalizes_common_catalog_and_inventory_header_variants(self):
        self.assertEqual(
            normalize_headers([
                "Nombre del artículo", "Código de barras", "Fecha de venta",
                "Stock actual",
            ]),
            ["name", "barcode", "sale_date", "stock_quantity"],
        )
        self.assertEqual(normalize_headers(["Existencia actual"]), ["stock_quantity"])

    def test_rejects_duplicate_normalized_headers(self):
        with self.assertRaises(ValueError):
            normalize_headers(["SKU", "codigo"])

    def test_normalizes_common_vendor_neutral_spanish_export_headers(self):
        self.assertEqual(
            normalize_headers([
                "Código artículo", "Unidades vendidas", "Importe total",
                "Número documento", "Fecha hora venta",
            ]),
            ["sku", "quantity_sold", "total_amount", "external_id", "sold_at"],
        )

    def test_normalizes_documented_de_preposition_header_variants(self):
        self.assertEqual(
            normalize_headers(["Código de producto", "Número de documento"]),
            ["sku", "external_id"],
        )

    def test_every_documented_spanish_alias_matches_the_csv_contract(self):
        aliases = {
            "name": ["Producto", "Nombre", "Nombre del producto", "Nombre del artículo"],
            "sku": ["Código", "Código de producto", "Código artículo"],
            "barcode": ["Código de barras"],
            "brand": ["Marca"],
            "category": ["Categoría"],
            "unit": ["Unidad"],
            "sale_date": ["Fecha", "Fecha de venta"],
            "quantity_sold": ["Cantidad", "Unidades", "Unidades vendidas"],
            "total_amount": ["Ventas", "Monto", "Importe total", "Total"],
            "stock_quantity": ["Existencia", "Existencia actual", "Stock actual"],
            "minimum_stock": ["Stock mínimo"],
            "price": ["Precio"],
            "source": ["Origen"],
            "external_id": ["Ticket", "Factura", "Número de documento", "ID transacción"],
            "sold_at": ["Fecha y hora", "Fecha hora venta"],
            "quantity": ["Cantidad vendida"],
            "unit_price": ["Precio unitario"],
            "discount": ["Descuento"],
        }
        for canonical, source_headers in aliases.items():
            for source_header in source_headers:
                with self.subTest(canonical=canonical, source_header=source_header):
                    self.assertEqual(normalize_headers([source_header]), [canonical])


class ImportCsvTests(unittest.TestCase):
    def test_normalizes_headers_with_accents_unicode_and_irregular_spacing(self):
        self.assertEqual(
            normalize_headers(["  CÓDIGO   ARTÍCULO  ", "UNIDADES\tVENDIDAS", "Importe-Total"]),
            ["sku", "quantity_sold", "total_amount"],
        )

    def test_parses_tab_delimited_catalog_csv(self):
        frame = parse_csv_bytes(
            "Código\tNombre del producto\tCategoría\nA-1\tArroz\tAbarrotes\n".encode("utf-8")
        )
        self.assertEqual(list(frame.columns), ["sku", "name", "category"])
        self.assertEqual(frame.iloc[0].to_dict(), {
            "sku": "A-1", "name": "Arroz", "category": "Abarrotes",
        })

    def test_parses_semicolon_csv_and_bom(self):
        frame = parse_csv_bytes(
            "\ufeffCódigo;Fecha;Cantidad;Total\nA-1;2026-11-30;2;5.00\n".encode("utf-8")
        )
        self.assertEqual(list(frame.columns), ["sku", "sale_date", "quantity_sold", "total_amount"])
        self.assertEqual(len(frame), 1)

    def test_rejects_empty_file(self):
        with self.assertRaises(ValueError):
            parse_csv_bytes(b"")

    def test_rejects_exact_duplicate_source_headers_before_pandas_renames_them(self):
        with self.assertRaisesRegex(ValueError, "columnas duplicadas"):
            parse_csv_bytes(b"sku,sku\nA-1,B-2\n")

    def test_rejects_alias_duplicate_source_headers_before_parsing_rows(self):
        with self.assertRaisesRegex(ValueError, "columnas duplicadas"):
            parse_csv_bytes("SKU,Código\nA-1,A-2\n".encode("utf-8"))


class ImportValidationTests(unittest.TestCase):
    def test_validates_daily_sales_row(self):
        result = validate_import_row("daily_sales", {
            "sku": "A-1",
            "sale_date": "2026-11-30",
            "quantity_sold": "2.5",
            "total_amount": "4.75",
        })
        self.assertEqual(result["quantity_sold"], "2.5")
        self.assertEqual(result["sale_date"], "2026-11-30")

    def test_rejects_negative_inventory(self):
        with self.assertRaises(ValueError):
            validate_import_row("inventory", {
                "sku": "A-1", "stock_quantity": "-2", "minimum_stock": "0"
            })

    def test_rejects_zero_price(self):
        with self.assertRaises(ValueError):
            validate_import_row("prices", {"sku": "A-1", "price": "0"})

    def test_products_require_name(self):
        with self.assertRaises(ValueError):
            validate_import_row("products", {"name": " "})

    def test_dataframe_returns_row_errors(self):
        frame = pd.DataFrame([
            {"sku": "A-1", "sale_date": "2026-11-30", "quantity_sold": "1", "total_amount": "2"},
            {"sku": "A-2", "sale_date": "not-a-date", "quantity_sold": "1", "total_amount": "2"},
        ])
        valid, errors = validate_dataframe("daily_sales", frame)
        self.assertEqual(len(valid), 1)
        self.assertEqual(errors[0]["row"], 3)

    def test_dataframe_rejects_duplicate_daily_sales_business_keys(self):
        frame = pd.DataFrame([
            {"sku": "A-1", "sale_date": "2026-11-30", "quantity_sold": "1", "total_amount": "2"},
            {"sku": "a-1", "sale_date": "2026-11-30", "quantity_sold": "3", "total_amount": "6"},
            {"sku": "A-1", "sale_date": "2026-12-01", "quantity_sold": "2", "total_amount": "4"},
        ])
        valid, errors = validate_dataframe("daily_sales", frame)
        self.assertEqual(len(valid), 2)
        self.assertEqual(errors[0]["row"], 3)
        self.assertIn("duplicado", errors[0]["error"])

    def test_dataframe_rejects_duplicate_inventory_skus_case_insensitively(self):
        frame = pd.DataFrame([
            {"sku": "ABC", "stock_quantity": "5"},
            {"sku": "abc", "stock_quantity": "8"},
        ])
        valid, errors = validate_dataframe("inventory", frame)
        self.assertEqual(len(valid), 1)
        self.assertEqual(errors[0]["row"], 3)

    def test_price_history_allows_multiple_observations_for_same_sku(self):
        frame = pd.DataFrame([
            {"sku": "A-1", "price": "1.25"},
            {"sku": "A-1", "price": "1.50"},
        ])
        valid, errors = validate_dataframe("prices", frame)
        self.assertEqual(len(valid), 2)
        self.assertEqual(errors, [])

    def test_import_is_marked_failed_if_product_lookup_raises(self):
        supabase = Mock()
        supabase.table.return_value.insert.return_value.select.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 77}
        )
        with patch("src.imports._load_products", side_effect=OSError("database unavailable")), patch(
            "src.imports._reconcile_import_ledger",
            return_value={"committed": 0, "rejected": 0, "unknown": 0, "unresolved": 0},
        ):
            with self.assertRaises(RuntimeError):
                _execute_import(
                    supabase,
                    {"user_id": "test-user"},
                    11,
                    "inventory.csv",
                    "inventory",
                    [],
                    [],
                )
        update_call = supabase.table.return_value.update.call_args
        self.assertEqual(update_call.args[0]["status"], "failed")
        self.assertEqual(update_call.args[0]["rows_processed"], 0)
        supabase.table.return_value.update.return_value.eq.return_value.eq.return_value.execute.assert_called_once()

    @patch("src.imports._load_products", side_effect=OSError("database unavailable"))
    @patch("src.imports._supports_file_hash", return_value=False)
    def test_interrupted_import_counts_all_rows_in_rejected_ticket(
        self, supports_hash, load_products
    ):
        supabase = Mock()
        supabase.table.return_value.insert.return_value.select.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 78}
        )
        valid = [
            {"row_number": 2, "values": {"sku": "A-1"}},
            {"row_number": 3, "values": {"sku": "B-1"}},
        ]
        validation_errors = [{
            "row": 0,
            "source_rows": [4, 5, 6],
            "rows_failed": 3,
            "error": "Se bloqueó el ticket completo.",
        }]
        with patch(
            "src.imports._reconcile_import_ledger",
            return_value={"committed": 0, "rejected": 5, "unknown": 0, "unresolved": 0},
        ), self.assertRaisesRegex(RuntimeError, "No se pudo completar"):
            _execute_import(
                supabase, {"user_id": "test-user"}, 11, "tickets.csv",
                "individual_sales", valid, validation_errors,
            )
        audit = supabase.table.return_value.update.call_args.args[0]
        self.assertEqual(audit["status"], "failed")
        self.assertEqual(audit["rows_processed"], 0)
        self.assertEqual(audit["rows_failed"], 5)

    def test_validates_individual_sale_line_and_default_discount(self):
        result = validate_import_row("individual_sales", {
            "external_id": "T-100",
            "sold_at": "2026-11-30 14:30:00",
            "sku": "A-1",
            "quantity": "2",
            "unit_price": "3.50",
        })
        self.assertEqual(result["external_id"], "T-100")
        self.assertEqual(result["discount"], "0")
        self.assertIn("-05:00", result["sold_at"])

    def test_rejects_discount_above_line_gross(self):
        with self.assertRaises(ValueError):
            validate_import_row("individual_sales", {
                "external_id": "T-100",
                "sold_at": "2026-11-30 14:30:00",
                "sku": "A-1",
                "quantity": "2",
                "unit_price": "3.50",
                "discount": "8",
            })

    def test_individual_sales_accepts_iso_8601_timestamp_with_explicit_offset(self):
        result = validate_import_row("individual_sales", {
            "external_id": "T-101",
            "sold_at": "2026-11-30T14:30:00-05:00",
            "sku": "A-1",
            "quantity": "1",
            "unit_price": "2.00",
        })
        self.assertEqual(result["sold_at"], "2026-11-30T14:30:00-05:00")

    def test_individual_sales_rejects_ambiguous_non_iso_timestamp(self):
        for timestamp in ("11/30/2026 14:30:00", "2026-11-30 2:30 PM", "30-11-2026 14:30:00"):
            with self.subTest(timestamp=timestamp):
                with self.assertRaisesRegex(ValueError, "ISO 8601"):
                    validate_import_row("individual_sales", {
                        "external_id": "T-102",
                        "sold_at": timestamp,
                        "sku": "A-1",
                        "quantity": "1",
                        "unit_price": "2.00",
                    })

    def test_individual_sales_group_ticket_into_one_atomic_rpc(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(
            data={"sale_id": 501, "duplicate": False, "items_inserted": 2, "provenance_rows": 2}
        )
        records = [
            {"row_number": 2, "values": {"external_id": "T-100", "sold_at": "2026-11-30T14:30:00-05:00", "sku": "A-1", "quantity": "1", "unit_price": "2.00", "discount": "0"}},
            {"row_number": 3, "values": {"external_id": "T-100", "sold_at": "2026-11-30T14:30:00-05:00", "sku": "A-2", "quantity": "2", "unit_price": "3.00", "discount": "0.50"}},
        ]
        processed, errors = _write_individual_sales(
            supabase, 72, 11, records, {"a-1": 101, "a-2": 102}
        )
        self.assertEqual(processed, 2)
        self.assertEqual(errors, [])
        supabase.rpc.assert_called_once()
        name, args = supabase.rpc.call_args.args
        self.assertEqual(name, "pri_import_sale_with_provenance")
        self.assertEqual(args["p_import_id"], 72)
        self.assertEqual(len(args["p_items"]), 2)
        self.assertEqual([item["source_row_number"] for item in args["p_items"]], [2, 3])

    def test_individual_ticket_with_missing_sku_is_not_sent_to_rpc(self):
        supabase = Mock()
        records = [
            {"row_number": 2, "values": {"external_id": "T-100", "sold_at": "2026-11-30T14:30:00-05:00", "sku": "MISSING", "quantity": "1", "unit_price": "2.00", "discount": "0"}},
        ]
        processed, errors = _write_individual_sales(supabase, 72, 11, records, {})
        self.assertEqual(processed, 0)
        self.assertEqual(len(errors), 1)
        supabase.rpc.assert_not_called()



class ProductRowProvenanceTests(unittest.TestCase):
    def test_product_rpc_persists_product_and_source_row_atomically(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(data={"accepted": True, "target_record_id": 901})
        records = [{"row_number": 7, "values": {"name": "Arroz", "sku": "AR-01", "barcode": None, "brand": "Marca", "category": "Abarrotes", "unit": "unidad"}}]
        processed, errors = _write_products_with_provenance(supabase, 72, 11, records, {})
        self.assertEqual(processed, 1)
        self.assertEqual(errors, [])
        name, args = supabase.rpc.call_args.args
        self.assertEqual(name, "pri_import_product_with_provenance")
        self.assertEqual(args["p_import_id"], 72)
        self.assertEqual(args["p_supermarket_id"], 11)
        self.assertEqual(args["p_source_row_number"], 7)
        self.assertEqual(args["p_sku"], "AR-01")

    def test_product_rpc_failure_is_reported_without_fallback_insert(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.side_effect = RuntimeError("duplicate")
        processed, errors = _write_products_with_provenance(supabase, 72, 11, [{"row_number": 8, "values": {"name": "Arroz", "sku": "AR-01"}}], {})
        self.assertEqual(processed, 0)
        self.assertEqual(errors[0]["row"], 8)
        self.assertTrue(errors[0]["outcome_unknown"])
        supabase.table.assert_called_with("csv_import_rows")

    def test_product_writer_requires_import_id(self):
        with self.assertRaisesRegex(ValueError, "identificador de procedencia"):
            _write_records(Mock(), "products", 11, [{"row_number": 2, "values": {"name": "Arroz"}}], {}, import_id=None)


class InventoryRowProvenanceTests(unittest.TestCase):
    def test_inventory_snapshot_uses_atomic_rpc_and_counts_duplicate_as_processed(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(
            data={"accepted": True, "duplicate": True, "target_record_id": 801}
        )
        records = [{
            "row_number": 9,
            "values": {"sku": "A-1", "stock_quantity": "12", "minimum_stock": "3"},
        }]
        processed, errors = _write_inventory_with_provenance(
            supabase, 72, 11, records, {"a-1": 101}
        )
        self.assertEqual(processed, 1)
        self.assertEqual(errors, [])
        name, args = supabase.rpc.call_args.args
        self.assertEqual(name, "pri_import_inventory_snapshot")
        self.assertEqual(args["p_import_id"], 72)
        self.assertEqual(args["p_supermarket_id"], 11)
        self.assertEqual(args["p_product_id"], 101)
        self.assertEqual(args["p_stock_quantity"], "12")
        self.assertEqual(args["p_minimum_stock"], "3")
        self.assertEqual(args["p_source_row_number"], 9)
        supabase.table.assert_not_called()

    def test_inventory_missing_sku_is_not_sent_to_rpc(self):
        supabase = Mock()
        processed, errors = _write_inventory_with_provenance(
            supabase, 72, 11,
            [{"row_number": 2, "values": {"sku": "MISSING", "stock_quantity": "1", "minimum_stock": "0"}}],
            {},
        )
        self.assertEqual(processed, 0)
        self.assertEqual(errors[0]["row"], 2)
        supabase.rpc.assert_not_called()

    def test_inventory_writer_requires_import_id(self):
        with self.assertRaisesRegex(ValueError, "identificador de procedencia"):
            _write_records(
                Mock(), "inventory", 11,
                [{"row_number": 2, "values": {"sku": "A-1", "stock_quantity": "1", "minimum_stock": "0"}}],
                {"a-1": 101}, import_id=None,
            )


class IndividualSalesProvenanceTests(unittest.TestCase):
    def test_ticket_writer_sends_all_rows_to_atomic_provenance_rpc(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(
            data={"sale_id": 501, "duplicate": False, "provenance_rows": 2}
        )
        records = [
            {"row_number": 8, "values": {
                "external_id": "POS-1", "sold_at": "2026-12-01T10:00:00-05:00",
                "sku": "A-1", "quantity": "2", "unit_price": "3.50", "discount": "1.00",
            }},
            {"row_number": 9, "values": {
                "external_id": "POS-1", "sold_at": "2026-12-01T10:00:00-05:00",
                "sku": "B-1", "quantity": "1", "unit_price": "4.00", "discount": "0",
            }},
        ]
        processed, errors = _write_individual_sales(
            supabase, 72, 11, records, {"a-1": 101, "b-1": 102}
        )
        self.assertEqual(processed, 2)
        self.assertEqual(errors, [])
        name, args = supabase.rpc.call_args.args
        self.assertEqual(name, "pri_import_sale_with_provenance")
        self.assertEqual(args["p_import_id"], 72)
        self.assertEqual(args["p_supermarket_id"], 11)
        self.assertEqual(args["p_external_id"], "POS-1")
        self.assertEqual([x["source_row_number"] for x in args["p_items"]], [8, 9])
        supabase.table.assert_not_called()

    def test_ticket_writer_links_identical_duplicate_instead_of_failing(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(
            data={"sale_id": 501, "duplicate": True, "provenance_rows": 1}
        )
        records = [{"row_number": 8, "values": {
            "external_id": "POS-1", "sold_at": "2026-12-01T10:00:00-05:00",
            "sku": "A-1", "quantity": "1", "unit_price": "3.50", "discount": "0",
        }}]
        processed, errors = _write_individual_sales(
            supabase, 72, 11, records, {"a-1": 101}
        )
        self.assertEqual(processed, 1)
        self.assertEqual(errors, [])

    def test_ticket_writer_rejects_different_sale_times_for_same_ticket(self):
        supabase = Mock()
        records = [
            {"row_number": 8, "values": {
                "external_id": "POS-1", "sold_at": "2026-12-01T10:00:00-05:00",
                "sku": "A-1", "quantity": "1", "unit_price": "3.50", "discount": "0",
            }},
            {"row_number": 9, "values": {
                "external_id": "POS-1", "sold_at": "2026-12-01T10:01:00-05:00",
                "sku": "B-1", "quantity": "1", "unit_price": "4.00", "discount": "0",
            }},
        ]
        processed, errors = _write_individual_sales(
            supabase, 72, 11, records, {"a-1": 101, "b-1": 102}
        )
        self.assertEqual(processed, 0)
        self.assertEqual(errors[0]["rows_failed"], 2)
        supabase.rpc.assert_not_called()

    def test_individual_sales_import_requires_import_id(self):
        with self.assertRaisesRegex(ValueError, "identificador de procedencia"):
            _write_records(
                Mock(), "individual_sales", 11,
                [{"row_number": 2, "values": {
                    "external_id": "POS-1", "sold_at": "2026-12-01T10:00:00-05:00",
                    "sku": "A-1", "quantity": "1", "unit_price": "3.50", "discount": "0",
                }}],
                {"a-1": 101}, import_id=None,
            )


class PriceRowProvenanceTests(unittest.TestCase):
    def test_price_writer_appends_observation_through_atomic_rpc(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(
            data={"accepted": True, "duplicate": True, "target_record_id": 901}
        )
        records = [{
            "row_number": 12,
            "values": {"sku": "A-1", "price": "2.50", "source": "ERP export"},
        }]
        processed, errors = _write_prices_with_provenance(
            supabase, 72, 11, records, {"a-1": 101}
        )
        self.assertEqual(processed, 1)
        self.assertEqual(errors, [])
        name, args = supabase.rpc.call_args.args
        self.assertEqual(name, "pri_import_price_with_provenance")
        self.assertEqual(args["p_import_id"], 72)
        self.assertEqual(args["p_supermarket_id"], 11)
        self.assertEqual(args["p_product_id"], 101)
        self.assertEqual(args["p_price"], "2.50")
        self.assertEqual(args["p_source"], "ERP export")
        self.assertEqual(args["p_source_row_number"], 12)
        supabase.table.assert_not_called()

    def test_price_missing_sku_is_not_sent_to_rpc(self):
        supabase = Mock()
        processed, errors = _write_prices_with_provenance(
            supabase, 72, 11,
            [{"row_number": 2, "values": {"sku": "MISSING", "price": "2.50"}}],
            {},
        )
        self.assertEqual(processed, 0)
        self.assertEqual(errors[0]["row"], 2)
        supabase.rpc.assert_not_called()

    def test_price_writer_requires_import_id(self):
        with self.assertRaisesRegex(ValueError, "identificador de procedencia"):
            _write_records(
                Mock(), "prices", 11,
                [{"row_number": 2, "values": {"sku": "A-1", "price": "2.50", "source": "csv"}}],
                {"a-1": 101}, import_id=None,
            )


class DailySalesProvenanceTests(unittest.TestCase):
    def test_daily_sales_rpc_persists_explicit_zero_and_row_provenance(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(
            data={"accepted": True, "import_id": 72}
        )
        records = [{
            "row_number": 4,
            "values": {
                "sku": "A-1",
                "sale_date": "2026-12-01",
                "quantity_sold": "0",
                "total_amount": "0",
            },
        }]
        processed, errors = _write_daily_sales_with_provenance(
            supabase, 72, 11, records, {"a-1": 101}
        )
        self.assertEqual(processed, 1)
        self.assertEqual(errors, [])
        supabase.rpc.assert_called_once()
        name, args = supabase.rpc.call_args.args
        self.assertEqual(name, "pri_import_daily_sales_observation")
        self.assertEqual(args["p_import_id"], 72)
        self.assertEqual(args["p_supermarket_id"], 11)
        self.assertEqual(args["p_product_id"], 101)
        self.assertEqual(args["p_quantity_sold"], "0")
        self.assertEqual(args["p_total_amount"], "0")
        self.assertEqual(args["p_source_row_number"], 4)

    def test_daily_sales_missing_sku_is_not_sent_to_rpc(self):
        supabase = Mock()
        processed, errors = _write_daily_sales_with_provenance(
            supabase, 72, 11,
            [{"row_number": 2, "values": {"sku": "MISSING"}}],
            {},
        )
        self.assertEqual(processed, 0)
        self.assertEqual(len(errors), 1)
        supabase.rpc.assert_not_called()

    def test_daily_sales_rpc_failure_is_reported_for_that_row(self):
        supabase = Mock()
        supabase.rpc.return_value.execute.side_effect = RuntimeError("duplicate")
        processed, errors = _write_daily_sales_with_provenance(
            supabase, 72, 11,
            [{
                "row_number": 8,
                "values": {
                    "sku": "A-1",
                    "sale_date": "2026-12-01",
                    "quantity_sold": "1",
                    "total_amount": "2",
                },
            }],
            {"a-1": 101},
        )
        self.assertEqual(processed, 0)
        self.assertEqual(errors[0]["row"], 8)


class ImportCoveragePeriodTests(unittest.TestCase):
    def test_daily_sales_coverage_selection_requires_ready_schema_and_two_dates(self):
        self.assertTrue(_has_valid_coverage_selection(True, (date(2026, 12, 1), date(2026, 12, 2))))
        self.assertFalse(_has_valid_coverage_selection(False, (date(2026, 12, 1), date(2026, 12, 2))))
        self.assertFalse(_has_valid_coverage_selection(True, (date(2026, 12, 1),)))
        self.assertFalse(_has_valid_coverage_selection(True, None))

    def test_daily_sales_provenance_migration_missing_fails_closed(self):
        supabase = Mock()

        def table_query(table_name):
            query = Mock()
            if table_name == "daily_sales_import_observations":
                query.select.return_value.limit.return_value.execute.side_effect = RuntimeError(
                    "relation daily_sales_import_observations does not exist"
                )
            else:
                query.select.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[])
            return query

        supabase.table.side_effect = table_query
        self.assertFalse(_supports_import_provenance(supabase, "daily_sales"))
        supabase.rpc.assert_not_called()

    def test_daily_sales_import_requires_declared_period(self):
        with self.assertRaisesRegex(ValueError, "declarar el período"):
            _execute_import(
                Mock(), {"user_id": "test-user"}, 11, "sales.csv",
                "daily_sales", [], [],
            )

    def test_daily_sales_import_rejects_row_outside_declared_period(self):
        with self.assertRaisesRegex(ValueError, "fuera del período"):
            _execute_import(
                Mock(), {"user_id": "test-user"}, 11, "sales.csv",
                "daily_sales",
                [{
                    "row_number": 2,
                    "values": {
                        "sku": "A-1",
                        "sale_date": "2026-12-02",
                        "quantity_sold": "1",
                        "total_amount": "2",
                    },
                }],
                [],
                coverage_start="2026-12-01",
                coverage_end="2026-12-01",
            )

    def test_daily_sales_import_rejects_period_over_366_days(self):
        with self.assertRaisesRegex(ValueError, "no superar 366 días"):
            _execute_import(
                Mock(), {"user_id": "test-user"}, 11, "sales.csv",
                "daily_sales", [], [],
                coverage_start="2025-01-01",
                coverage_end="2026-01-02",
            )


class ImportIdempotencyTests(unittest.TestCase):
    def test_completed_same_file_is_classified_as_duplicate(self):
        result = _duplicate_import_result({
            "id": 91, "status": "completed", "rows_processed": 12,
            "rows_failed": 0, "created_at": "2026-11-30T06:00:00Z",
        })
        self.assertEqual(result["status"], "duplicate")
        self.assertEqual(result["import_id"], 91)
        self.assertEqual(result["processed"], 12)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(result["previous_status"], "completed")
        self.assertTrue(result["writes_skipped"])

    def test_partial_and_failed_same_file_require_reconciliation(self):
        for previous_status in ("partial", "failed"):
            with self.subTest(previous_status=previous_status):
                result = _duplicate_import_result({
                    "id": 92, "status": previous_status,
                    "rows_processed": 4, "rows_failed": 2,
                })
                self.assertEqual(result["status"], "recovery_required")
                self.assertEqual(result["previous_status"], previous_status)
                self.assertTrue(result["writes_skipped"])

    def test_processing_and_unknown_same_file_require_manual_intervention(self):
        for previous_status in ("processing", "pending", None, "unexpected"):
            with self.subTest(previous_status=previous_status):
                result = _duplicate_import_result({
                    "id": 93, "status": previous_status,
                    "rows_processed": 1, "rows_failed": 0,
                })
                self.assertEqual(result["status"], "manual_intervention")
                self.assertTrue(result["writes_skipped"])

    @patch("src.imports._find_import_by_hash")
    @patch("src.imports._supports_file_hash", return_value=True)
    def test_same_file_hash_skips_all_business_writes(self, supports_hash, find_hash):
        find_hash.return_value = {
            "id": 44,
            "status": "completed",
            "rows_processed": 3,
            "rows_failed": 0,
        }
        supabase = Mock()
        result = _execute_import(
            supabase,
            {"user_id": "test-user"},
            11,
            "inventory.csv",
            "inventory",
            [{"row_number": 2, "values": {"sku": "A-1", "stock_quantity": "5", "minimum_stock": "0"}}],
            [],
            file_hash="a" * 64,
        )
        self.assertEqual(result["status"], "duplicate")
        self.assertEqual(result["import_id"], 44)
        supabase.table.assert_not_called()
        supports_hash.assert_called_once_with(supabase)
        find_hash.assert_called_once_with(supabase, 11, "inventory", "a" * 64)



if __name__ == "__main__":
    unittest.main()


class SyntheticImportExampleContractTests(unittest.TestCase):
    """Keep the published training CSVs executable against the real validators."""

    EXAMPLES = __import__("pathlib").Path(__file__).parent.parent / "docs" / "import-templates" / "examples"

    def _load_validated_example(self, filename, import_type):
        raw = (self.EXAMPLES / filename).read_bytes()
        frame = parse_csv_bytes(raw)
        valid, errors = validate_dataframe(import_type, frame)
        self.assertEqual(errors, [], f"{filename} contiene errores: {errors}")
        self.assertEqual(len(valid), len(frame), f"{filename}: filas descartadas")
        return [record["values"] for record in valid]

    def test_all_published_csv_examples_pass_the_import_validators(self):
        expected = {
            "products.csv": ("products", 2),
            "inventory.csv": ("inventory", 2),
            "daily_sales.csv": ("daily_sales", 4),
            "individual_sales.csv": ("individual_sales", 3),
            "prices.csv": ("prices", 2),
        }
        for filename, (import_type, expected_rows) in expected.items():
            with self.subTest(filename=filename):
                valid = self._load_validated_example(filename, import_type)
                self.assertEqual(len(valid), expected_rows)

    def test_synthetic_examples_share_the_same_product_skus(self):
        products = self._load_validated_example("products.csv", "products")
        expected_skus = {str(row["sku"]).casefold() for row in products}
        for filename in ("inventory.csv", "daily_sales.csv", "individual_sales.csv", "prices.csv"):
            with self.subTest(filename=filename):
                import_type = filename.removesuffix(".csv")
                rows = self._load_validated_example(filename, import_type)
                observed = {str(row["sku"]).casefold() for row in rows}
                self.assertLessEqual(observed, expected_skus)

    def test_daily_sales_example_declares_two_consecutive_dates_and_explicit_zero(self):
        rows = self._load_validated_example("daily_sales.csv", "daily_sales")
        dates = {str(row["sale_date"]) for row in rows}
        self.assertEqual(dates, {"2026-11-30", "2026-12-01"})
        zero_rows = [
            row for row in rows
            if float(row["quantity_sold"]) == 0 and float(row["total_amount"]) == 0
        ]
        self.assertEqual(len(zero_rows), 1)

    def test_individual_sales_example_keeps_ticket_lines_groupable(self):
        rows = self._load_validated_example("individual_sales.csv", "individual_sales")
        ticket = [row for row in rows if row["external_id"] == "TICKET-DEMO-1001"]
        self.assertEqual(len(ticket), 2)
        self.assertEqual(len({row["sold_at"] for row in ticket}), 1)


class IndividualSalesTicketValidationAtomicityTests(unittest.TestCase):
    def test_invalid_line_blocks_all_other_lines_of_the_same_ticket(self):
        frame = pd.DataFrame([
            {"external_id": "T-100", "sold_at": "2026-12-01T10:00:00", "sku": "A-1",
             "quantity": "2", "unit_price": "3.00"},
            {"external_id": "T-100", "sold_at": "2026-12-01T10:00:00", "sku": "B-1",
             "quantity": "-1", "unit_price": "4.00"},
            {"external_id": "T-200", "sold_at": "2026-12-01T11:00:00", "sku": "C-1",
             "quantity": "1", "unit_price": "5.00"},
        ])
        valid, errors = validate_dataframe("individual_sales", frame)
        self.assertEqual(
            [(row["values"]["external_id"], row["values"]["sku"]) for row in valid],
            [("T-200", "C-1")],
        )
        self.assertTrue(any("No se guardó ninguna línea de ese ticket" in e["error"] for e in errors))
        self.assertEqual(_failed_row_count(errors), 2)

    def test_invalid_ticket_identifier_blocks_the_entire_file(self):
        frame = pd.DataFrame([
            {"external_id": "T-100", "sold_at": "2026-12-01T10:00:00", "sku": "A-1",
             "quantity": "1", "unit_price": "3.00"},
            {"external_id": "", "sold_at": "2026-12-01T11:00:00", "sku": "B-1",
             "quantity": "1", "unit_price": "4.00"},
        ])
        valid, errors = validate_dataframe("individual_sales", frame)
        self.assertEqual(valid, [])
        self.assertEqual(_failed_row_count(errors), 2)
        self.assertTrue(any("archivo completo" in e["error"] for e in errors))


class ImportExecutionOutcomeTests(unittest.TestCase):
    """Exercise the orchestration contract without connecting to a live database."""

    @patch("src.imports._capture_inventory_import_baseline")
    @patch("src.imports._write_records", return_value=(3, []))
    @patch("src.imports._load_products", return_value={"demo-001": 101})
    @patch("src.imports._supports_file_hash", return_value=False)
    @patch("src.imports._reconcile_import_ledger", return_value={
        "committed": 1, "rejected": 0, "unknown": 0, "unresolved": 0,
    })
    def test_successful_import_persists_completed_audit_summary(
        self, reconcile_ledger, supports_hash, load_products, write_records, capture_baseline
    ):
        supabase = Mock()
        supabase.table.return_value.insert.return_value.select.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 501}
        )
        result = _execute_import(
            supabase, {"user_id": "test-user"}, 11, "inventory.csv",
            "inventory",
            [{"row_number": 2, "values": {"sku": "DEMO-001"}}],
            [],
        )
        self.assertEqual(
            {key: result[key] for key in ("import_id", "processed", "failed", "status")},
            {"import_id": 501, "processed": 1, "failed": 0, "status": "completed"},
        )
        audit = supabase.table.return_value.update.call_args.args[0]
        self.assertEqual(audit["status"], "completed")
        self.assertEqual(audit["rows_processed"], 1)
        self.assertEqual(audit["rows_failed"], 0)
        self.assertIsNone(audit["error_details"])
        write_records.assert_called_once()

    @patch("src.imports._write_records", return_value=(1, [
        {"row": 3, "source_rows": [3, 4], "error": "rejected ticket", "rows_failed": 2},
    ]))
    @patch("src.imports._load_products", return_value={"demo-001": 101})
    @patch("src.imports._record_import_row_outcomes", return_value=1)
    @patch("src.imports._supports_file_hash", return_value=False)
    @patch("src.imports._reconcile_import_ledger", return_value={
        "committed": 1, "rejected": 2, "unknown": 0, "unresolved": 0,
    })
    def test_partial_import_counts_rejected_ticket_lines_and_persists_errors(
        self, reconcile_ledger, supports_hash, record_outcomes, load_products, write_records
    ):
        supabase = Mock()
        supabase.table.return_value.insert.return_value.select.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 502}
        )
        result = _execute_import(
            supabase, {"user_id": "test-user"}, 11, "tickets.csv",
            "individual_sales",
            [
                {"row_number": 2, "values": {"sku": "DEMO-001"}},
                {"row_number": 3, "values": {"sku": "DEMO-002"}},
                {"row_number": 4, "values": {"sku": "DEMO-003"}},
            ],
            [],
        )
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 2)
        audit = supabase.table.return_value.update.call_args.args[0]
        self.assertEqual(audit["status"], "partial")
        self.assertEqual(audit["rows_processed"], 1)
        self.assertEqual(audit["rows_failed"], 2)
        self.assertEqual(len(audit["error_details"]), 1)
        self.assertEqual(audit["error_details"][0]["rows_failed"], 2)

    @patch("src.imports._capture_inventory_import_baseline")
    @patch("src.imports._write_records", return_value=(0, [
        {"row": 2, "error": "write rejected"},
    ]))
    @patch("src.imports._load_products", return_value={"demo-001": 101})
    @patch("src.imports._record_import_row_outcomes", return_value=1)
    @patch("src.imports._supports_file_hash", return_value=False)
    @patch("src.imports._reconcile_import_ledger", return_value={
        "committed": 0, "rejected": 1, "unknown": 0, "unresolved": 0,
    })
    def test_import_with_no_successful_rows_is_marked_failed(
        self, reconcile_ledger, supports_hash, record_outcomes, load_products, write_records, capture_baseline
    ):
        supabase = Mock()
        supabase.table.return_value.insert.return_value.select.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 503}
        )
        result = _execute_import(
            supabase, {"user_id": "test-user"}, 11, "inventory.csv",
            "inventory",
            [{"row_number": 2, "values": {"sku": "DEMO-001"}}],
            [],
        )
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["processed"], 0)
        self.assertEqual(result["failed"], 1)
        audit = supabase.table.return_value.update.call_args.args[0]
        self.assertEqual(audit["status"], "failed")
        self.assertEqual(audit["rows_failed"], 1)


class RpcOutcomeReconciliationTests(unittest.TestCase):
    def test_committed_row_ledger_resolves_lost_rpc_response(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = SimpleNamespace(
            data=[{"source_row_number": 8, "status": "committed", "target_table": "products", "target_record_id": 901}]
        )
        self.assertEqual(_reconcile_rpc_outcome(supabase, 72, [8], "products"), "committed")

    def test_missing_row_ledger_is_ambiguous_not_rollback(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = SimpleNamespace(data=[])
        self.assertEqual(_reconcile_rpc_outcome(supabase, 72, [8], "products"), "unknown")

    def test_unreadable_row_ledger_is_ambiguous(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.side_effect = OSError("network timeout")
        self.assertEqual(_reconcile_rpc_outcome(supabase, 72, [8], "products"), "unknown")

    def test_ticket_requires_all_rows_to_point_to_same_sale(self):
        supabase = Mock()
        query = supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.execute
        query.side_effect = [
            SimpleNamespace(data=[{"source_row_number": 8, "status": "committed", "target_table": "sales", "target_record_id": 501}]),
            SimpleNamespace(data=[{"source_row_number": 9, "status": "committed", "target_table": "sales", "target_record_id": 501}]),
        ]
        self.assertEqual(_reconcile_rpc_outcome(supabase, 72, [9, 8], "sales"), "committed")

    def test_ticket_with_split_target_ids_remains_ambiguous(self):
        supabase = Mock()
        query = supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.execute
        query.side_effect = [
            SimpleNamespace(data=[{"source_row_number": 8, "status": "committed", "target_table": "sales", "target_record_id": 501}]),
            SimpleNamespace(data=[{"source_row_number": 9, "status": "committed", "target_table": "sales", "target_record_id": 502}]),
        ]
        self.assertEqual(_reconcile_rpc_outcome(supabase, 72, [8, 9], "sales"), "unknown")


class UnresolvedImportAuditFailureTests(unittest.TestCase):
    @patch("src.imports._capture_inventory_import_baseline")
    @patch("src.imports._write_records", return_value=(0, [
        {"row": 2, "error": "outcome not confirmed", "outcome_unknown": True},
    ]))
    @patch("src.imports._load_products", return_value={"demo-001": 101})
    @patch("src.imports._record_import_row_outcomes", return_value=1)
    @patch("src.imports._supports_file_hash", return_value=False)
    @patch("src.imports._reconcile_import_ledger", return_value={
        "committed": 0, "rejected": 0, "unknown": 1, "unresolved": 0,
    })
    def test_audit_update_failure_does_not_reclassify_unknown_write_as_failed(
        self, reconcile_ledger, supports_hash, record_outcomes, load_products, write_records, capture_baseline
    ):
        supabase = Mock()
        supabase.table.return_value.insert.return_value.select.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 504}
        )
        update_execute = (
            supabase.table.return_value.update.return_value
            .eq.return_value.eq.return_value.execute
        )
        update_execute.side_effect = [OSError("database unavailable"), SimpleNamespace(data=None)]

        with self.assertRaisesRegex(RuntimeError, "No se pudo completar"):
            _execute_import(
                supabase, {"user_id": "test-user"}, 11, "inventory.csv",
                "inventory",
                [{"row_number": 2, "values": {"sku": "DEMO-001"}}],
                [],
            )

        recovery_payload = supabase.table.return_value.update.call_args_list[1].args[0]
        self.assertEqual(recovery_payload["status"], "processing")
        self.assertEqual(recovery_payload["rows_processed"], 0)
        self.assertEqual(recovery_payload["rows_failed"], 0)


class CsvRecoveryCandidateContractTests(unittest.TestCase):
    def test_product_candidate_uses_exact_destination_fields_and_nulls(self):
        candidates = _build_recovery_candidates("products", [{
            "row_number": 2,
            "values": {
                "name": "Arroz", "sku": "A-1", "barcode": None,
                "brand": None, "category": "Granos", "unit": "kg",
            },
        }], {})
        self.assertEqual(candidates, [{
            "source_row_numbers": [2],
            "payload": {
                "name": "Arroz", "sku": "A-1", "barcode": None,
                "brand": None, "category": "Granos", "unit": "kg",
            },
        }])

    def test_daily_sales_candidate_resolves_sku_to_branch_product_id(self):
        candidates = _build_recovery_candidates("daily_sales", [{
            "row_number": 7,
            "values": {
                "sku": "A-1", "sale_date": "2026-12-01",
                "quantity_sold": "2.500", "total_amount": "3.75",
            },
        }], {"a-1": 91})
        self.assertEqual(candidates[0]["payload"], {
            "product_id": 91, "sale_date": "2026-12-01",
            "quantity_sold": 2.5, "total_amount": 3.75,
        })

    def test_daily_sales_candidate_rounds_to_destination_numeric_scales(self):
        candidates = _build_recovery_candidates("daily_sales", [{
            "row_number": 8,
            "values": {
                "sku": "A-1", "sale_date": "2026-12-01",
                "quantity_sold": "1.2345", "total_amount": "2.345",
            },
        }], {"a-1": 91})
        self.assertEqual(candidates[0]["payload"]["quantity_sold"], 1.235)
        self.assertEqual(candidates[0]["payload"]["total_amount"], 2.35)

    def test_price_candidate_uses_destination_source_default(self):
        candidates = _build_recovery_candidates("prices", [{
            "row_number": 3,
            "values": {"sku": "A-1", "price": "1.25", "source": "csv"},
        }], {"a-1": 91})
        self.assertEqual(candidates[0]["payload"], {
            "product_id": 91, "price": 1.25, "source": "csv",
        })

    def test_price_candidate_rounds_to_numeric_two_decimal_destination(self):
        candidates = _build_recovery_candidates("prices", [{
            "row_number": 5,
            "values": {"sku": "A-1", "price": "1.005", "source": "csv"},
        }], {"a-1": 91})
        self.assertEqual(candidates[0]["payload"]["price"], 1.01)

    def test_pos_candidate_is_one_utc_normalized_ticket_with_sorted_lines(self):
        candidates = _build_recovery_candidates("individual_sales", [
            {"row_number": 4, "values": {
                "external_id": "T-1", "sold_at": "2026-12-01T10:00:00-05:00",
                "sku": "B-1", "quantity": "1.000", "unit_price": "2.00", "discount": "0",
            }},
            {"row_number": 2, "values": {
                "external_id": "T-1", "sold_at": "2026-12-01T10:00:00-05:00",
                "sku": "A-1", "quantity": "2", "unit_price": "3.00", "discount": "1.00",
            }},
        ], {"a-1": 10, "b-1": 20})
        self.assertEqual(candidates[0]["source_row_numbers"], [4, 2])
        self.assertEqual(candidates[0]["payload"]["sold_at_utc"], "2026-12-01T15:00:00.000000")
        self.assertEqual(candidates[0]["payload"]["total_amount"], 7)
        self.assertEqual(
            [item["product_id"] for item in candidates[0]["payload"]["items"]],
            [10, 20],
        )

    def test_pos_candidate_rounds_each_item_to_destination_numeric_scales(self):
        candidates = _build_recovery_candidates("individual_sales", [{
            "row_number": 9,
            "values": {
                "external_id": "T-2", "sold_at": "2026-12-01T10:00:00Z",
                "sku": "A-1", "quantity": "1.2345",
                "unit_price": "2.345", "discount": "0.005",
            },
        }], {"a-1": 10})
        item = candidates[0]["payload"]["items"][0]
        self.assertEqual(item["quantity"], 1.235)
        self.assertEqual(item["unit_price"], 2.35)
        self.assertEqual(item["discount"], 0.01)

    def test_inventory_candidate_uses_product_and_destination_quantities(self):
        candidates = _build_recovery_candidates("inventory", [{
            "row_number": 12,
            "values": {
                "sku": "A-1", "stock_quantity": "4.5678",
                "minimum_stock": "1.2345",
            },
        }], {"a-1": 91})
        self.assertEqual(candidates, [{
            "source_row_numbers": [12],
            "payload": {
                "product_id": 91,
                "stock_quantity": 4.568,
                "minimum_stock": 1.235,
            },
        }])


class CsvRecoveryOrchestrationTests(unittest.TestCase):
    def test_recovery_matches_committed_rows_and_finalizes_child_import(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 70, "import_type": "daily_sales",
                  "coverage_start": "2026-12-01", "coverage_end": "2026-12-02"}
        )
        responses = {
            "pri_claim_csv_import_recovery": {
                "accepted": True, "idempotent": False, "status": "processing", "recovery_import_id": 71, "recovery_attempt_id": 8,
            },
            "pri_match_csv_import_recovery_rows": {
                "accepted": True, "matched_rows": [2], "replay_rows": [], "matched_count": 1,
            },
            "pri_finalize_csv_import_recovery": {
                "accepted": True, "status": "completed", "committed": 1,
                "rejected": 0, "unknown": 0, "unresolved": 0,
            },
        }
        supabase.rpc.side_effect = lambda name, args: SimpleNamespace(
            execute=lambda: SimpleNamespace(data=responses[name])
        )
        valid = [{
            "row_number": 2,
            "values": {
                "sku": "A-1", "sale_date": "2026-12-01",
                "quantity_sold": "1", "total_amount": "2",
            },
        }]
        with patch("src.imports._load_products", return_value={"a-1": 101}), \
             patch("src.imports._record_import_row_outcomes", return_value=0), \
             patch("src.imports._write_records", return_value=(0, [])) as write_records:
            result = recover_csv_import(
                supabase, {"user_id": "test-user"}, 11, 70,
                "corrected.csv", valid, [],
            )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["matched"], 1)
        self.assertEqual(result["replayed"], 0)
        write_records.assert_called_once()
        self.assertEqual(write_records.call_args.args[3], [])
        self.assertEqual(
            supabase.rpc.call_args_list[-1].args[0],
            "pri_finalize_csv_import_recovery",
        )

    def test_inventory_recovery_requires_rows_before_claiming(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 70, "import_type": "inventory"}
        )
        with self.assertRaisesRegex(ValueError, "no contiene filas"):
            recover_csv_import(
                supabase, {"user_id": "test-user"}, 11, 70,
                "corrected.csv", [], [],
            )
        supabase.rpc.assert_not_called()


    def test_recovery_retry_after_terminal_claim_returns_durable_result_without_writes(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 70, "import_type": "daily_sales",
                  "coverage_start": "2026-12-01", "coverage_end": "2026-12-02"}
        )
        supabase.rpc.return_value.execute.return_value = SimpleNamespace(data={
            "accepted": True, "idempotent": True, "status": "completed",
            "recovery_attempt_id": 8, "recovery_import_id": 71,
            "committed": 1, "rejected": 0, "unknown": 0, "unresolved": 0,
        })
        valid = [{
            "row_number": 2,
            "values": {
                "sku": "A-1", "sale_date": "2026-12-01",
                "quantity_sold": "1", "total_amount": "2",
            },
        }]
        with patch("src.imports._load_products", return_value={"a-1": 101}), patch("src.imports._write_records") as write_records:
            result = recover_csv_import(
                supabase, {"user_id": "test-user"}, 11, 70,
                "renamed-corrected.csv", valid, [],
            )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["processed"], 1)
        self.assertTrue(result["writes_skipped"])
        write_records.assert_not_called()
        self.assertEqual(supabase.rpc.call_args.args[0], "pri_claim_csv_import_recovery")
        args = supabase.rpc.call_args.args[1]
        self.assertEqual(args["p_request_manifest"]["original_import_id"], 70)
        self.assertEqual(args["p_request_manifest"]["branch_id"], 11)
        self.assertEqual(args["p_request_manifest"]["expected_rows"], [2])
        self.assertEqual(args["p_request_manifest"]["candidates"][0]["source_row_numbers"], [2])

    def test_recovery_retry_after_lost_claim_response_resumes_same_attempt(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 70, "import_type": "daily_sales",
                  "coverage_start": "2026-12-01", "coverage_end": "2026-12-02"}
        )
        rpc_calls = []
        responses = [
            {"accepted": True, "idempotent": True, "status": "processing",
             "recovery_attempt_id": 8, "recovery_import_id": 71,
             "committed": 0, "rejected": 0, "unknown": 0, "unresolved": 1},
            {"accepted": True, "matched_rows": [], "replay_rows": [2]},
            {"accepted": True, "status": "completed", "committed": 1, "rejected": 0},
        ]

        def rpc_side_effect(name, params):
            rpc_calls.append(name)
            payload = responses.pop(0)
            return SimpleNamespace(execute=lambda: SimpleNamespace(data=payload))

        supabase.rpc.side_effect = rpc_side_effect
        valid = [{
            "row_number": 2,
            "values": {
                "sku": "A-1", "sale_date": "2026-12-01",
                "quantity_sold": "1", "total_amount": "2",
            },
        }]
        with patch("src.imports._load_products", return_value={"a-1": 101}), \
             patch("src.imports._write_records", return_value=(1, [])) as write_records, \
             patch("src.imports._record_import_row_outcomes"):
            result = recover_csv_import(
                supabase, {"user_id": "test-user"}, 11, 70,
                "corrected.csv", valid, [],
            )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["import_id"], 71)
        self.assertEqual(rpc_calls, [
            "pri_claim_csv_import_recovery",
            "pri_match_csv_import_recovery_rows",
            "pri_finalize_csv_import_recovery",
        ])
        write_records.assert_called_once()

    def test_recovery_request_manifest_is_stable_for_identical_canonical_payload(self):
        from src.imports import _recovery_request_manifest

        candidates = [{"source_row_numbers": [2], "payload": {"sku": "A-1"}}]
        first = _recovery_request_manifest(70, 11, "products", [2], candidates, [])
        second = _recovery_request_manifest(70, 11, "products", [2], candidates, [])
        self.assertEqual(first, second)
        self.assertEqual(first["expected_rows"], [2])
        self.assertEqual(first["candidates"], candidates)



    def test_recovery_rejects_overlapping_match_and_replay_sets(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 70, "import_type": "daily_sales",
                  "coverage_start": "2026-12-01", "coverage_end": "2026-12-02"}
        )
        responses = {
            "pri_claim_csv_import_recovery": {
                "accepted": True, "idempotent": False, "status": "processing", "recovery_import_id": 71, "recovery_attempt_id": 8,
            },
            "pri_match_csv_import_recovery_rows": {
                "accepted": True, "matched_rows": [2], "replay_rows": [2, 3],
            },
        }
        supabase.rpc.side_effect = lambda name, args: SimpleNamespace(
            execute=lambda: SimpleNamespace(data=responses[name])
        )
        valid = [
            {"row_number": 2, "values": {"sale_date": "2026-12-01"}},
            {"row_number": 3, "values": {"sale_date": "2026-12-02"}},
        ]
        candidates = [
            {"source_row_numbers": [2], "payload": {"value": "a"}},
            {"source_row_numbers": [3], "payload": {"value": "b"}},
        ]
        with patch("src.imports._load_products", return_value={}), \
             patch("src.imports._build_recovery_candidates", return_value=candidates), \
             patch("src.imports._write_records") as write_records:
            with self.assertRaisesRegex(RuntimeError, "no cubrió de forma consistente"):
                recover_csv_import(
                    supabase, {"user_id": "test-user"}, 11, 70,
                    "corrected.csv", valid, [],
                )
        write_records.assert_not_called()
        self.assertEqual(
            [call.args[0] for call in supabase.rpc.call_args_list],
            ["pri_claim_csv_import_recovery", "pri_match_csv_import_recovery_rows"],
        )

    def test_recovery_never_splits_an_individual_sales_ticket(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.eq.return_value.eq.return_value.single.return_value.execute.return_value = SimpleNamespace(
            data={"id": 70, "import_type": "individual_sales"}
        )
        responses = {
            "pri_claim_csv_import_recovery": {
                "accepted": True, "idempotent": False, "status": "processing", "recovery_import_id": 71, "recovery_attempt_id": 8,
            },
            "pri_match_csv_import_recovery_rows": {
                "accepted": True, "matched_rows": [2], "replay_rows": [3],
            },
        }
        supabase.rpc.side_effect = lambda name, args: SimpleNamespace(
            execute=lambda: SimpleNamespace(data=responses[name])
        )
        valid = [
            {"row_number": 2, "values": {"external_id": "TICKET-1"}},
            {"row_number": 3, "values": {"external_id": "TICKET-1"}},
        ]
        candidates = [
            {"source_row_numbers": [2], "payload": {"ticket": "TICKET-1"}},
            {"source_row_numbers": [3], "payload": {"ticket": "TICKET-1"}},
        ]
        with patch("src.imports._load_products", return_value={}), \
             patch("src.imports._build_recovery_candidates", return_value=candidates), \
             patch("src.imports._write_records") as write_records:
            with self.assertRaisesRegex(RuntimeError, "separar las líneas de un ticket POS"):
                recover_csv_import(
                    supabase, {"user_id": "test-user"}, 11, 70,
                    "corrected.csv", valid, [],
                )
        write_records.assert_not_called()
        self.assertEqual(
            [call.args[0] for call in supabase.rpc.call_args_list],
            ["pri_claim_csv_import_recovery", "pri_match_csv_import_recovery_rows"],
        )


class CsvRecoveryUiReadinessTests(unittest.TestCase):
    def test_recovery_controls_only_include_partial_or_failed_imports_by_same_uploader(self):
        history = [
            {"id": 1, "uploaded_by": "actor-1", "status": "partial", "import_type": "products"},
            {"id": 2, "uploaded_by": "actor-1", "status": "failed", "import_type": "inventory"},
            {"id": 3, "uploaded_by": "actor-2", "status": "partial", "import_type": "products"},
            {"id": 4, "uploaded_by": "actor-1", "status": "completed", "import_type": "products"},
            {"id": 5, "uploaded_by": "actor-1", "status": "processing", "import_type": "prices"},
            {"id": 6, "uploaded_by": "actor-1", "status": "partial", "import_type": "unknown"},
        ]
        eligible = _recovery_eligible_imports(history, {"user_id": "actor-1"})
        self.assertEqual([item["id"] for item in eligible], [1, 2])
        self.assertEqual(_recovery_eligible_imports(history, {}), [])

    def test_recovery_schema_probe_fails_closed_when_table_is_missing(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.limit.return_value.execute.side_effect = RuntimeError(
            "relation csv_import_recovery_attempts does not exist"
        )
        self.assertFalse(_supports_csv_recovery(supabase))
        supabase.rpc.assert_not_called()

    def test_recovery_schema_probe_requires_all_three_rpc_contracts(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[])
        error = RuntimeError("Invalid recovery request")
        error.code = "22023"
        supabase.rpc.return_value.execute.side_effect = error
        self.assertTrue(_supports_csv_recovery(supabase))
        self.assertEqual(
            [call.args[0] for call in supabase.rpc.call_args_list],
            [
                "pri_claim_csv_import_recovery",
                "pri_match_csv_import_recovery_rows",
                "pri_finalize_csv_import_recovery",
            ],
        )

    def test_recovery_schema_probe_rejects_missing_rpc(self):
        supabase = Mock()
        supabase.table.return_value.select.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[])
        first_error = RuntimeError("Invalid request")
        first_error.code = "22023"
        missing_rpc = RuntimeError("Could not find the function pri_match_csv_import_recovery_rows")
        missing_rpc.code = "PGRST202"
        supabase.rpc.return_value.execute.side_effect = [first_error, missing_rpc]
        self.assertFalse(_supports_csv_recovery(supabase))


class UniversalImportUploadTests(unittest.TestCase):
    def test_excel_upload_normalizes_headers_into_existing_import_contract(self):
        uploaded = SimpleNamespace(name="inventario.xlsx", getvalue=lambda: b"excel-bytes")
        frame = pd.DataFrame([{"Código": "A-1", "Existencia actual": "12"}])
        with patch("src.imports.pd.read_excel", return_value=frame):
            parsed = _parse_import_upload(uploaded)
        self.assertEqual(list(parsed.columns), ["sku", "stock_quantity"])

    def test_pdf_upload_uses_bounded_text_table_reader_and_canonical_headers(self):
        uploaded = SimpleNamespace(name="inventario.pdf", getvalue=lambda: b"pdf-bytes")
        frame = pd.DataFrame([{"Código": "A-1", "Existencia": "12"}])
        with patch("src.integration_center._read_upload", return_value=frame):
            parsed = _parse_import_upload(uploaded)
        self.assertEqual(list(parsed.columns), ["sku", "stock_quantity"])

    def test_excel_upload_rejects_duplicate_canonical_headers(self):
        uploaded = SimpleNamespace(name="inventario.xlsx", getvalue=lambda: b"excel-bytes")
        frame = pd.DataFrame([{"SKU": "A-1", "Código": "A-1"}])
        with patch("src.imports.pd.read_excel", return_value=frame):
            with self.assertRaisesRegex(ValueError, "columnas duplicadas"):
                _parse_import_upload(uploaded)

    def test_upload_rejects_unsupported_extension(self):
        uploaded = SimpleNamespace(name="datos.docx", getvalue=lambda: b"data")
        with self.assertRaisesRegex(ValueError, "Formato no admitido"):
            _parse_import_upload(uploaded)
