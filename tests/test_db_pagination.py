"""Offline tests for PostgREST pagination helper."""

import unittest

from src.db_pagination import PaginationLimitExceeded, fetch_all_pages


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.start = 0
        self.end = 0
        self.ranges = []

    def range(self, start, end):
        self.start = start
        self.end = end
        self.ranges.append((start, end))
        return self

    def execute(self):
        return FakeResponse(self.rows[self.start:self.end + 1])


class PaginationTests(unittest.TestCase):
    def test_fetches_all_rows_across_multiple_pages(self):
        query = FakeQuery([{"id": n} for n in range(7)])
        result = fetch_all_pages(query, page_size=3)
        self.assertEqual([row["id"] for row in result], list(range(7)))
        self.assertEqual(query.ranges, [(0, 2), (3, 5), (6, 8)])

    def test_empty_result_returns_empty_list(self):
        self.assertEqual(fetch_all_pages(FakeQuery([]), page_size=2), [])

    def test_exact_page_boundary_fetches_final_empty_page(self):
        query = FakeQuery([{"id": n} for n in range(4)])
        result = fetch_all_pages(query, page_size=2)
        self.assertEqual(len(result), 4)
        self.assertEqual(query.ranges, [(0, 1), (2, 3), (4, 5)])

    def test_exact_max_rows_is_returned_as_complete(self):
        query = FakeQuery([{"id": n} for n in range(5)])
        result = fetch_all_pages(query, page_size=2, max_rows=5)
        self.assertEqual([row["id"] for row in result], list(range(5)))
        self.assertEqual(query.ranges, [(0, 1), (2, 3), (4, 4), (5, 5)])

    def test_more_than_max_rows_raises_instead_of_truncating(self):
        query = FakeQuery([{"id": n} for n in range(6)])
        with self.assertRaises(PaginationLimitExceeded):
            fetch_all_pages(query, page_size=2, max_rows=5)
        self.assertEqual(query.ranges[-1], (5, 5))

    def test_invalid_page_size_or_limit_is_rejected(self):
        for size in (0, -1, 1.5, True):
            with self.subTest(page_size=size):
                with self.assertRaises(ValueError):
                    fetch_all_pages(FakeQuery([]), page_size=size)
        for limit in (0, -1, 1.5, True):
            with self.subTest(max_rows=limit):
                with self.assertRaises(ValueError):
                    fetch_all_pages(FakeQuery([]), max_rows=limit)


if __name__ == "__main__":
    unittest.main()
