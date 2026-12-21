"""Offline security tests for the PRI AI tools engine.

Run with: python -m unittest discover -s tests -v
These tests do not call Gemini or require live Supabase credentials.
"""
import unittest
from unittest.mock import patch

from src.pri_ai_core import tools


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.selected = None
        self.start = 0
        self.end = None

    def select(self, columns):
        self.selected = columns
        return self

    def eq(self, column, value):
        self.filters.append(("eq", column, value))
        return self

    def gte(self, column, value):
        self.filters.append(("gte", column, value))
        return self

    def lte(self, column, value):
        self.filters.append(("lte", column, value))
        return self

    def lt(self, column, value):
        self.filters.append(("lt", column, value))
        return self

    def order(self, column, desc=False):
        self.filters.append(("order", column, desc) if desc else ("order", column))
        return self

    def limit(self, value):
        self.filters.append(("limit", value))
        return self

    def in_(self, column, values):
        self.filters.append(("in", column, values))
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        return self

    def execute(self):
        rows = list(self.rows)
        if self.end is not None:
            rows = rows[self.start:self.end + 1]
        return FakeResponse(rows)


class FakePagedQuery:
    def __init__(self, rows):
        self.rows = list(rows)
        self.filters = []
        self.start = 0
        self.end = None

    def select(self, _columns):
        return self

    def eq(self, column, value):
        self.filters.append(("eq", column, value))
        return self

    def in_(self, column, values):
        self.filters.append(("in", column, set(values)))
        return self

    def order(self, _column):
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        return self

    def execute(self):
        rows = list(self.rows)
        for kind, column, value in self.filters:
            if kind == "eq":
                rows = [row for row in rows if row.get(column) == value]
            else:
                rows = [row for row in rows if row.get(column) in value]
        if self.end is not None:
            rows = rows[self.start:self.end + 1]
        return FakeResponse(rows)


class FakeRolePermissionSupabase:
    def __init__(self, tables):
        self.tables_data = tables
        self.queried_tables = []

    def table(self, name):
        self.queried_tables.append(name)
        return FakePagedQuery(self.tables_data.get(name, []))


class FakeFilteredSalesQuery:
    def __init__(self, rows):
        self.rows = list(rows)
        self.filters = []
        self.start = 0
        self.end = None
        self.descending = False
        self.fetched_rows = 0

    def select(self, _columns):
        return self

    def eq(self, column, value):
        self.filters.append(("eq", column, value))
        return self

    def gte(self, column, value):
        self.filters.append(("gte", column, value))
        return self

    def lte(self, column, value):
        self.filters.append(("lte", column, value))
        return self

    def lt(self, column, value):
        self.filters.append(("lt", column, value))
        return self

    def order(self, column, desc=False):
        self.order_column = column
        self.descending = desc
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        return self

    def execute(self):
        rows = list(self.rows)
        for kind, column, value in self.filters:
            if kind == "eq":
                rows = [row for row in rows if row.get(column) == value]
            elif kind == "gte":
                rows = [row for row in rows if row.get(column) >= value]
            elif kind == "lte":
                rows = [row for row in rows if row.get(column) <= value]
            elif kind == "lt":
                rows = [row for row in rows if row.get(column) < value]
        rows.sort(
            key=lambda row: row.get(self.order_column),
            reverse=self.descending,
        )
        page = rows[self.start:self.end + 1]
        self.fetched_rows += len(page)
        return FakeResponse(page)


class FakeFilteredSalesSupabase:
    def __init__(self, rows):
        self.rows = list(rows)
        self.queries = []

    def table(self, _name):
        query = FakeFilteredSalesQuery(self.rows)
        self.queries.append(query)
        return query


class FakeSupabase:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.query = FakeQuery(self.rows)
        self.tables = []

    def table(self, name):
        self.tables.append(name)
        return self.query


def principal(
    *, sales_read=False, super_admin=False, operational_evidence_read=False
):
    permissions = ["sales.read"] if sales_read else []
    if operational_evidence_read:
        permissions.append("operational_evidence.read")
    return {
        "user_id": "test-user",
        "platform_role": "super_admin" if super_admin else "employee",
        "is_super_admin": super_admin,
        "organizations": [
            {"id": 6, "name": "Organización A", "is_active": True},
        ],
        "branches": [
            {
                "id": 11,
                "name": "Sucursal A",
                "organization_id": 6,
                "is_active": True,
            },
        ],
        "permissions_by_branch": {"11": permissions},
        "permissions_by_organization": {},
    }


class PriAIToolsSecurityTests(unittest.TestCase):
    def run_tool(self, supabase, name, arguments, current_principal):
        with patch.object(
            tools, "get_current_principal", return_value=current_principal
        ):
            return tools.execute_tool(supabase, name, arguments)

    def test_unknown_tool_is_rejected(self):
        with self.assertRaises(tools.ToolExecutionError):
            self.run_tool(FakeSupabase(), "delete_everything", {}, principal())

    def test_unknown_arguments_are_rejected(self):
        with self.assertRaises(tools.ToolExecutionError):
            self.run_tool(
                FakeSupabase(),
                "list_accessible_organizations",
                {"include_private": True},
                principal(),
            )

    def test_branch_outside_scope_is_rejected(self):
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                FakeSupabase(),
                "get_branch_permissions",
                {"branch_id": 999},
                principal(),
            )

    def test_role_permissions_outside_scope_are_rejected_before_query(self):
        supabase = FakeSupabase()
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                supabase,
                "get_role_permissions",
                {"role_slug": "owner", "organization_id": 999},
                principal(),
            )
        self.assertEqual(supabase.tables, [])

    def test_role_permissions_fetches_more_than_one_thousand_assignments(self):
        permission_count = 1205
        supabase = FakeRolePermissionSupabase({
            "roles": [{
                "id": 60,
                "organization_id": 6,
                "name": "Owner",
                "slug": "owner",
            }],
            "role_permissions": [
                {"role_id": 60, "permission_id": index}
                for index in range(1, permission_count + 1)
            ],
            "permissions": [
                {"id": index, "permission_key": f"module.{index}.read"}
                for index in range(1, permission_count + 1)
            ],
        })

        result = self.run_tool(
            supabase,
            "get_role_permissions",
            {"role_slug": "owner"},
            principal(),
        )

        role = result["result"]["roles"][0]
        self.assertEqual(role["permission_count"], permission_count)
        self.assertEqual(len(role["permissions"]), permission_count)
        self.assertEqual(role["permissions"][0], "module.1.read")
        self.assertEqual(role["permissions"][-1], "module.999.read")
        self.assertEqual(
            supabase.queried_tables,
            ["roles", "role_permissions", "permissions"],
        )

    def test_product_sales_anomalies_requires_exact_branch_permission(self):
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                FakeFilteredSalesSupabase([]),
                "get_product_sales_anomalies",
                {
                    "branch_id": 11,
                    "product_id": 501,
                    "start_date": "2026-11-09",
                    "end_date": "2026-11-09",
                },
                principal(sales_read=False),
            )

    def test_product_sales_anomalies_are_scoped_and_use_observed_history(self):
        rows = [
            {
                "supermarket_id": 11,
                "product_id": 501,
                "sale_date": f"2026-11-{day:02d}",
                "quantity_sold": 20,
            }
            for day in range(1, 9)
        ]
        rows.append({
            "supermarket_id": 11,
            "product_id": 501,
            "sale_date": "2026-11-09",
            "quantity_sold": 5,
        })
        # A different product must never enter this product's baseline.
        rows.extend([
            {
                "supermarket_id": 11,
                "product_id": 999,
                "sale_date": f"2026-11-{day:02d}",
                "quantity_sold": 500,
            }
            for day in range(1, 10)
        ])
        supabase = FakeFilteredSalesSupabase(rows)
        result = self.run_tool(
            supabase,
            "get_product_sales_anomalies",
            {
                "branch_id": 11,
                "product_id": 501,
                "start_date": "2026-11-09",
                "end_date": "2026-11-09",
            },
            principal(sales_read=True),
        )

        analysis = result["result"]
        self.assertEqual(analysis["product_id"], 501)
        self.assertEqual(analysis["source_records_count"], 1)
        self.assertEqual(analysis["baseline_observed_days_count"], 8)
        self.assertEqual(len(analysis["anomalies"]), 1)
        self.assertEqual(analysis["anomalies"][0]["type"], "drop")
        self.assertTrue(analysis["read_only"])
        self.assertFalse(analysis["forecast_generated"])
        self.assertTrue(all(
            ("eq", "product_id", 501) in query.filters
            for query in supabase.queries
        ))

    def test_product_sales_anomalies_rejects_out_of_scope_branch(self):
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                FakeFilteredSalesSupabase([]),
                "get_product_sales_anomalies",
                {
                    "branch_id": 999,
                    "product_id": 501,
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-09",
                },
                principal(sales_read=True),
            )

    def test_sales_query_requires_exact_branch_permission(self):
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                FakeSupabase(),
                "get_sales_summary",
                {
                    "branch_id": 11,
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-07",
                },
                principal(sales_read=False),
            )

    def test_sales_query_is_scoped_and_aggregated(self):
        supabase = FakeSupabase([
            {
                "sale_date": "2026-11-01",
                "quantity_sold": 3,
                "total_amount": 10.50,
            },
            {
                "sale_date": "2026-11-01",
                "quantity_sold": 2,
                "total_amount": 7.25,
            },
            {
                "sale_date": "2026-11-02",
                "quantity_sold": 1,
                "total_amount": 4.00,
            },
        ])
        result = self.run_tool(
            supabase,
            "get_sales_summary",
            {
                "branch_id": 11,
                "start_date": "2026-11-01",
                "end_date": "2026-11-02",
            },
            principal(sales_read=True),
        )

        summary = result["result"]
        self.assertEqual(result["ok"], True)
        self.assertEqual(summary["branch"]["id"], 11)
        self.assertEqual(summary["records_count"], 3)
        self.assertEqual(summary["units_sold"], 6.0)
        self.assertEqual(summary["sales_amount"], 21.75)
        self.assertTrue(summary["read_only"])
        self.assertIn(("eq", "supermarket_id", 11), supabase.query.filters)
        self.assertIn(("gte", "sale_date", "2026-11-01"), supabase.query.filters)
        self.assertIn(("lte", "sale_date", "2026-11-02"), supabase.query.filters)

    def test_sales_summary_fetches_all_postgrest_pages(self):
        supabase = FakeSupabase([
            {
                "sale_date": "2026-11-01",
                "quantity_sold": 1,
                "total_amount": 2.50,
            }
            for _ in range(1205)
        ])

        result = self.run_tool(
            supabase,
            "get_sales_summary",
            {
                "branch_id": 11,
                "start_date": "2026-11-01",
                "end_date": "2026-11-30",
            },
            principal(sales_read=True),
        )

        summary = result["result"]
        self.assertEqual(summary["records_count"], 1205)
        self.assertEqual(summary["units_sold"], 1205.0)
        self.assertEqual(summary["sales_amount"], 3012.5)
        self.assertEqual(summary["daily_breakdown"][0]["records"], 1205)

    def test_sales_summary_fails_closed_above_safe_row_limit(self):
        supabase = FakeSupabase([
            {
                "sale_date": "2026-11-01",
                "quantity_sold": 1,
                "total_amount": 2.50,
            }
            for _ in range(5001)
        ])

        with self.assertRaisesRegex(
            tools.ToolExecutionError, "límite seguro de 5,000"
        ):
            self.run_tool(
                supabase,
                "get_sales_summary",
                {
                    "branch_id": 11,
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-30",
                },
                principal(sales_read=True),
            )

    def test_consolidated_sales_analysis_aggregates_authorized_branches(self):
        supabase = FakeSupabase([
            {
                "sale_date": "2026-11-01",
                "quantity_sold": 3,
                "total_amount": 10.50,
            },
            {
                "sale_date": "2026-11-02",
                "quantity_sold": 2,
                "total_amount": 7.25,
            },
        ])
        current = principal(sales_read=True)
        current["branches"].append({
            "id": 12,
            "name": "Sucursal B",
            "organization_id": 6,
            "is_active": True,
        })
        current["permissions_by_branch"]["12"] = ["sales.read"]

        result = self.run_tool(
            supabase,
            "get_consolidated_sales_analysis",
            {
                "start_date": "2026-11-01",
                "end_date": "2026-11-30",
            },
            current,
        )

        summary = result["result"]
        self.assertEqual(summary["status"], "complete")
        self.assertEqual(summary["branches_queried"], 2)
        self.assertEqual(summary["branches_with_data"], 2)
        self.assertEqual(summary["totals"]["records_count"], 4)
        self.assertEqual(summary["totals"]["units_sold"], 10.0)
        self.assertEqual(summary["totals"]["sales_amount"], 35.5)
        self.assertEqual(len(summary["branches"]), 2)
        self.assertEqual(summary["monthly_breakdown"][0]["month"], "2026-11")
        self.assertEqual(supabase.tables, ["daily_sales", "daily_sales"])
        self.assertIn(
            ("eq", "supermarket_id", 11),
            supabase.query.filters,
        )
        self.assertIn(
            ("eq", "supermarket_id", 12),
            supabase.query.filters,
        )
        self.assertTrue(summary["read_only"])

    def test_consolidated_sales_never_queries_branch_without_sales_permission(self):
        supabase = FakeSupabase([{
            "sale_date": "2026-11-01",
            "quantity_sold": 3,
            "total_amount": 10.50,
        }])
        current = principal(sales_read=True)
        current["branches"].append({
            "id": 12,
            "name": "Sucursal B",
            "organization_id": 6,
            "is_active": True,
        })
        current["permissions_by_branch"]["12"] = []

        result = self.run_tool(
            supabase,
            "get_consolidated_sales_analysis",
            {
                "start_date": "2026-11-01",
                "end_date": "2026-11-30",
            },
            current,
        )

        summary = result["result"]
        self.assertEqual(summary["branches_available_with_sales_permission"], 1)
        self.assertEqual(summary["branches_queried"], 1)
        self.assertEqual([item["branch_id"] for item in summary["branches"]], [11])
        self.assertEqual(supabase.tables, ["daily_sales"])

    def test_consolidated_sales_does_not_treat_missing_records_as_zero_sales(self):
        supabase = FakeSupabase([])
        result = self.run_tool(
            supabase,
            "get_consolidated_sales_analysis",
            {
                "start_date": "2026-11-01",
                "end_date": "2026-11-30",
            },
            principal(sales_read=True),
        )

        summary = result["result"]
        self.assertEqual(summary["status"], "partial")
        self.assertIsNone(summary["totals"])
        self.assertEqual(summary["branches_with_data"], 0)
        self.assertEqual(
            summary["branches_without_records"][0]["status"],
            "no_records_returned",
        )

    def test_consolidated_sales_rejects_period_over_366_days(self):
        with self.assertRaises(tools.ToolExecutionError):
            self.run_tool(
                FakeSupabase(),
                "get_consolidated_sales_analysis",
                {
                    "start_date": "2025-01-01",
                    "end_date": "2026-01-02",
                },
                principal(sales_read=True),
            )

    def test_sales_period_over_366_days_is_rejected(self):
        with self.assertRaises(tools.ToolExecutionError):
            self.run_tool(
                FakeSupabase(),
                "get_sales_summary",
                {
                    "branch_id": 11,
                    "start_date": "2025-01-01",
                    "end_date": "2026-01-02",
                },
                principal(sales_read=True),
            )

    def test_sales_tool_is_not_offered_without_sales_permission(self):
        definitions = tools.get_tool_definitions(principal(sales_read=False))
        names = {item["function"]["name"] for item in definitions}
        self.assertNotIn("get_sales_summary", names)
        self.assertNotIn("get_consolidated_sales_analysis", names)

    def test_sales_tool_is_offered_with_sales_permission(self):
        definitions = tools.get_tool_definitions(principal(sales_read=True))
        names = {item["function"]["name"] for item in definitions}
        self.assertIn("get_sales_summary", names)
        self.assertIn("get_consolidated_sales_analysis", names)

    def test_sales_anomaly_tool_requires_exact_branch_permission(self):
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                FakeSupabase(),
                "get_sales_anomalies",
                {
                    "branch_id": 11,
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-30",
                },
                principal(sales_read=False),
            )

    def test_sales_anomaly_tool_detects_drop_from_observed_history(self):
        from datetime import date, timedelta

        rows = [
            {
                "supermarket_id": 11,
                "sale_date": (date(2026, 11, 1) + timedelta(days=index)).isoformat(),
                "quantity_sold": 10 if index < 9 else 2,
            }
            for index in range(10)
        ]
        supabase = FakeFilteredSalesSupabase(rows)
        result = self.run_tool(
            supabase,
            "get_sales_anomalies",
            {
                "branch_id": 11,
                "start_date": "2026-11-01",
                "end_date": "2026-11-30",
            },
            principal(sales_read=True),
        )

        summary = result["result"]
        self.assertTrue(summary["read_only"])
        self.assertEqual(summary["source"], "daily_sales")
        self.assertEqual(summary["observed_days_count"], 10)
        self.assertEqual(len(summary["anomalies"]), 1)
        self.assertEqual(summary["anomalies"][0]["type"], "drop")
        self.assertEqual(summary["anomalies"][0]["date"], "2026-11-10")
        self.assertEqual(summary["anomalies"][0]["relative_change_percent"], -80.0)

    def test_sales_anomaly_tool_uses_pre_period_observations_as_baseline(self):
        from datetime import date, timedelta

        rows = [
            {
                "supermarket_id": 11,
                "sale_date": (date(2026, 10, 23) + timedelta(days=index)).isoformat(),
                "quantity_sold": 10 if index < 8 else 2,
            }
            for index in range(9)
        ]
        result = self.run_tool(
            FakeFilteredSalesSupabase(rows),
            "get_sales_anomalies",
            {
                "branch_id": 11,
                "start_date": "2026-10-31",
                "end_date": "2026-11-02",
            },
            principal(sales_read=True),
        )["result"]

        self.assertEqual(result["baseline_observed_days_count"], 8)
        self.assertEqual(result["observed_days_count"], 1)
        self.assertEqual([item["date"] for item in result["anomalies"]], ["2026-10-31"])
        self.assertEqual(result["anomalies"][0]["type"], "drop")

    def test_sales_anomaly_history_scan_stops_after_complete_recent_days(self):
        from datetime import date, timedelta

        rows = []
        first_day = date(2026, 10, 12)
        for day_index in range(20):
            day = (first_day + timedelta(days=day_index)).isoformat()
            rows.extend(
                {
                    "supermarket_id": 11,
                    "sale_date": day,
                    "quantity_sold": 0.1,
                }
                for _ in range(100)
            )
        rows.append({
            "supermarket_id": 11,
            "sale_date": "2026-11-01",
            "quantity_sold": 2,
        })
        supabase = FakeFilteredSalesSupabase(rows)

        result = self.run_tool(
            supabase,
            "get_sales_anomalies",
            {
                "branch_id": 11,
                "start_date": "2026-11-01",
                "end_date": "2026-11-02",
            },
            principal(sales_read=True),
        )["result"]

        history_query = supabase.queries[1]
        self.assertEqual(result["baseline_observed_days_count"], 14)
        self.assertEqual(result["observed_days_count"], 1)
        self.assertEqual(result["source_records_count"], 1)
        self.assertEqual(result["anomalies"][0]["date"], "2026-11-01")
        self.assertEqual(result["anomalies"][0]["type"], "drop")
        self.assertEqual(history_query.fetched_rows, 1500)
        self.assertLess(history_query.fetched_rows, 2000)

    def test_sales_anomaly_tool_is_offered_only_with_sales_permission(self):
        denied = tools.get_tool_definitions(principal(sales_read=False))
        allowed = tools.get_tool_definitions(principal(sales_read=True))
        self.assertNotIn(
            "get_sales_anomalies",
            {item["function"]["name"] for item in denied},
        )
        self.assertIn(
            "get_sales_anomalies",
            {item["function"]["name"] for item in allowed},
        )

    def test_forecast_readiness_tool_requires_sales_and_evidence_permissions(self):
        sales_only = tools.get_tool_definitions(principal(sales_read=True))
        both = tools.get_tool_definitions(principal(
            sales_read=True, operational_evidence_read=True
        ))
        sales_only_names = {
            item["function"]["name"] for item in sales_only
        }
        both_names = {item["function"]["name"] for item in both}
        self.assertNotIn(
            "assess_product_demand_forecast_readiness", sales_only_names
        )
        self.assertIn(
            "assess_product_demand_forecast_readiness", both_names
        )

    @patch(
        "src.pri_intelligence.trusted_evidence.load_approved_operational_evidence_contract",
        return_value={
            "status": "incomplete_evidence",
            "operational_evidence_ready": False,
            "forecast_eligible": False,
            "reason": "Falta un lote aprobado de calendario.",
        },
    )
    def test_forecast_readiness_fails_closed_without_approved_calendar(
        self, load_operational
    ):
        current = principal(
            sales_read=True, operational_evidence_read=True
        )
        result = self.run_tool(
            FakeSupabase(),
            "assess_product_demand_forecast_readiness",
            {
                "branch_id": 11,
                "product_id": 123,
                "start_date": "2026-10-01",
                "end_date": "2026-11-30",
            },
            current,
        )["result"]

        load_operational.assert_called_once()
        self.assertEqual(result["status"], "not_forecastable")
        self.assertIsNone(result["forecast"])
        self.assertFalse(result["gates"]["approved_calendar_and_assortment"])
        self.assertFalse(result["gates"]["forecast_eligible"])
        self.assertTrue(result["read_only"])

    @patch(
        "src.pri_intelligence.availability_gated_coverage.assess_approved_product_historical_coverage",
        return_value={
            "status": "historical_coverage_assessed_forecast_blocked",
            "availability_evidence_ready": True,
            "coverage": {
                "status": "ready_for_baseline",
                "counts": {"observed": 42, "missing_observation": 0},
            },
        },
    )
    @patch(
        "src.pri_intelligence.sales_evidence.load_daily_sales_coverage_evidence"
    )
    @patch(
        "src.pri_intelligence.product_availability_evidence.load_approved_product_availability_contract",
        return_value={
            "status": "availability_classified",
            "availability_evidence_ready": True,
            "provenance": {"batch_id": 2},
            "classification": {"counts": {"confirmed_available": 42}},
        },
    )
    @patch(
        "src.pri_intelligence.trusted_evidence.load_approved_operational_evidence_contract"
    )
    def test_complete_structural_evidence_still_does_not_approve_forecast(
        self, operational, availability, sales, assessment
    ):
        from datetime import date, timedelta

        start = date(2026, 10, 1)
        days = [
            (start + timedelta(days=offset)).isoformat()
            for offset in range(42)
        ]
        operational.return_value = {
            "operational_evidence_ready": True,
            "calendar": {"operating_dates": days},
            "assortment": {
                "daily": [
                    {"date": day, "status": "assorted"} for day in days
                ]
            },
            "provenance": {"calendar_batch_id": 1},
        }
        sales.return_value = {
            "sales_evidence_loaded": True,
            "observations": [
                {"sale_date": day, "units_sold": 3.0} for day in days
            ],
        }

        result = self.run_tool(
            FakeSupabase(),
            "assess_product_demand_forecast_readiness",
            {
                "branch_id": 11,
                "product_id": 123,
                "start_date": days[0],
                "end_date": days[-1],
            },
            principal(
                sales_read=True, operational_evidence_read=True
            ),
        )["result"]

        self.assertEqual(result["status"], "forecast_readiness_assessed")
        self.assertTrue(result["gates"]["approved_calendar_and_assortment"])
        self.assertTrue(result["gates"]["approved_daily_availability"])
        self.assertTrue(result["gates"]["complete_sales_coverage"])
        self.assertFalse(result["gates"]["source_authenticity_verified"])
        self.assertFalse(result["gates"]["model_evaluation_approved"])
        self.assertFalse(result["gates"]["forecast_eligible"])
        self.assertIsNone(result["forecast"])
        self.assertTrue(result["read_only"])
        assessment.assert_called_once()

    def test_forecast_readiness_rejects_missing_evidence_permission(self):
        with self.assertRaises(tools.AuthorizationError):
            self.run_tool(
                FakeSupabase(),
                "assess_product_demand_forecast_readiness",
                {
                    "branch_id": 11,
                    "product_id": 123,
                    "start_date": "2026-10-01",
                    "end_date": "2026-11-30",
                },
                principal(sales_read=True),
            )

    def test_engine_has_no_write_tools_or_arbitrary_sql(self):
        status = tools.get_tools_engine_status()
        self.assertEqual(status["database_write_tools"], 0)
        self.assertFalse(status["arbitrary_sql_enabled"])
        self.assertEqual(status["registered_tool_count"], 12)
        self.assertEqual(status["database_read_tools"], 6)


if __name__ == "__main__":
    unittest.main()
