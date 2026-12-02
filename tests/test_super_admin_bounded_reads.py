"""Behavior tests for bounded Super Admin catalogue reads."""
import unittest

from src.super_admin import consultar_tabla, obtener_organizaciones, obtener_supermercados


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    def __init__(self, rows):
        self.rows = list(rows)
        self.columns = "*"
        self.start = 0
        self.end = len(self.rows) - 1
        self.ranges = []

    def select(self, columns):
        self.columns = columns
        return self

    def order(self, _column, desc=False):
        return self

    def eq(self, column, value):
        self.rows = [row for row in self.rows if row.get(column) == value]
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        self.ranges.append((start, end))
        return self

    def execute(self):
        page = self.rows[self.start:self.end + 1]
        if self.columns != "*":
            selected = [column.strip() for column in self.columns.split(",")]
            page = [{key: row.get(key) for key in selected} for row in page]
        return FakeResponse(page)


class FakeSupabase:
    def __init__(self, tables):
        self.tables = tables
        self.queries = {}

    def table(self, name):
        query = FakeQuery(self.tables.get(name, []))
        self.queries.setdefault(name, []).append(query)
        return query


class SuperAdminBoundedReadTests(unittest.TestCase):
    def test_organizations_fetch_every_page_and_keep_active_filter(self):
        rows = [
            {"id": index, "is_active": index % 2 == 0}
            for index in range(1, 2003)
        ]
        supabase = FakeSupabase({"organizations": rows})

        result = obtener_organizaciones(supabase, solo_activas=True)

        self.assertEqual(len(result), 1001)
        self.assertTrue(all(row["is_active"] for row in result))
        self.assertEqual(
            supabase.queries["organizations"][0].ranges,
            [(0, 999), (1000, 1999)],
        )

    def test_branches_fetch_every_page_without_truncation(self):
        rows = [{"id": index, "organization_id": 7} for index in range(2050)]
        supabase = FakeSupabase({"Supermarkets": rows})

        result = obtener_supermercados(supabase)

        self.assertEqual([row["id"] for row in result], list(range(2050)))
        self.assertEqual(len(supabase.queries["Supermarkets"][0].ranges), 3)

    def test_profile_metrics_use_minimal_columns_and_fetch_all_pages(self):
        rows = [
            {
                "id": index,
                "full_name": f"Employee {index}",
                "role": "employee",
                "is_active": True,
                "supermarket_id": 11,
                "private_note": "x",
            }
            for index in range(1005)
        ]
        supabase = FakeSupabase({"profiles": rows})

        result = consultar_tabla(supabase, "profiles")

        self.assertEqual(len(result), 1005)
        self.assertEqual(result[0]["full_name"], "Employee 0")
        self.assertEqual(result[0]["supermarket_id"], 11)
        self.assertNotIn("private_note", result[0])
        self.assertEqual(
            supabase.queries["profiles"][0].ranges,
            [(0, 999), (1000, 1999)],
        )


if __name__ == "__main__":
    unittest.main()
