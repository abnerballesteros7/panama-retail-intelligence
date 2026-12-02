"""Regression tests for bounded administrative list reads."""
import unittest

from src.admin_user_management import _active_owner_memberships
from src.user_access_requests import load_pending_access_requests


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    def __init__(self, rows):
        self.rows = list(rows)
        self.filters = []
        self.start = 0
        self.end = None
        self.limit_count = None
        self.ranges = []
        self.selected_columns = None

    def select(self, columns):
        self.selected_columns = columns
        return self

    def eq(self, column, value):
        self.filters.append(("eq", column, value))
        return self

    def neq(self, column, value):
        self.filters.append(("neq", column, value))
        return self

    def in_(self, column, values):
        self.filters.append(("in", column, set(values)))
        return self

    def order(self, _column, **_kwargs):
        return self

    def limit(self, count):
        self.limit_count = count
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        self.ranges.append((start, end))
        return self

    def execute(self):
        rows = list(self.rows)
        for kind, column, value in self.filters:
            if kind == "eq":
                rows = [row for row in rows if row.get(column) == value]
            elif kind == "neq":
                rows = [row for row in rows if row.get(column) != value]
            else:
                rows = [row for row in rows if row.get(column) in value]
        if self.limit_count is not None:
            rows = rows[:self.limit_count]
        if self.end is not None:
            rows = rows[self.start:self.end + 1]
        return FakeResponse(rows)


class FakeAdmin:
    def __init__(self, tables):
        self.tables = tables
        self.queries = {}

    def table(self, name):
        query = FakeQuery(self.tables.get(name, []))
        self.queries.setdefault(name, []).append(query)
        return query


class AdminBoundedReadTests(unittest.TestCase):
    def test_access_request_inbox_loads_all_pending_and_processing_rows(self):
        count = 1205
        rows = [
            {
                "id": index,
                "status": "pending" if index % 2 else "processing",
                "created_at": f"2026-12-{(index % 28) + 1:02d}T00:00:00Z",
            }
            for index in range(1, count + 1)
        ]
        rows.append({"id": count + 1, "status": "rejected", "created_at": "2026-12-01T00:00:00Z"})
        admin = FakeAdmin({"user_access_requests": rows})

        result = load_pending_access_requests(admin)

        self.assertEqual(len(result), count)
        self.assertTrue(all(row["status"] in {"pending", "processing"} for row in result))
        self.assertEqual(
            admin.queries["user_access_requests"][0].ranges,
            [(0, 999), (1000, 1999)],
        )
        self.assertEqual(
            admin.queries["user_access_requests"][0].selected_columns,
            "id, status, email, organization_id, branch_id, requested_role_id, full_name, created_at",
        )

    def test_last_owner_guard_reads_all_owner_memberships(self):
        count = 1205
        admin = FakeAdmin({
            "organization_members": [
                {
                    "organization_id": index,
                    "user_id": "owner-1",
                    "role": "owner",
                    "is_active": True,
                }
                for index in range(1, count + 1)
            ]
        })

        result = _active_owner_memberships(admin, "owner-1")

        self.assertEqual(len(result), count)
        self.assertEqual(result[0]["organization_id"], 1)
        self.assertEqual(result[-1]["organization_id"], count)
        self.assertEqual(
            admin.queries["organization_members"][0].ranges,
            [(0, 999), (1000, 1999)],
        )


if __name__ == "__main__":
    unittest.main()
