"""Small helpers for bounded PostgREST pagination."""

from __future__ import annotations

from typing import Any


def fetch_all_pages(query: Any, page_size: int = 1000) -> list[dict]:
    """Execute a PostgREST query in stable offset pages until exhausted."""
    if not isinstance(page_size, int) or page_size < 1:
        raise ValueError("page_size must be a positive integer")

    rows: list[dict] = []
    offset = 0
    while True:
        response = query.range(offset, offset + page_size - 1).execute()
        page = getattr(response, "data", None) or []
        if not isinstance(page, list):
            raise ValueError("Supabase devolvió una página no válida.")
        rows.extend(page)
        if len(page) < page_size:
            return rows
        offset += page_size
