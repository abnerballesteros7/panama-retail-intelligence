"""Small helpers for bounded PostgREST pagination."""

from __future__ import annotations

from typing import Any


DEFAULT_MAX_FETCH_ROWS = 50_000


class PaginationLimitExceeded(RuntimeError):
    """Raised instead of silently returning incomplete query results."""


def fetch_all_pages(
    query: Any,
    page_size: int = 1000,
    *,
    max_rows: int = DEFAULT_MAX_FETCH_ROWS,
) -> list[dict]:
    """Fetch every matching row, failing closed when the safety limit is exceeded.

    The helper deliberately raises when more than max_rows records exist.
    It never truncates a result and presents it as complete. The one-row probe
    at the boundary distinguishes an exact-size result from an oversized one.
    """
    if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size < 1:
        raise ValueError("page_size must be a positive integer")
    if isinstance(max_rows, bool) or not isinstance(max_rows, int) or max_rows < 1:
        raise ValueError("max_rows must be a positive integer")

    rows: list[dict] = []
    offset = 0
    while True:
        remaining = max_rows - len(rows)
        if remaining == 0:
            response = query.range(offset, offset).execute()
            probe = getattr(response, "data", None) or []
            if not isinstance(probe, list):
                raise ValueError("Supabase devolvió una página no válida.")
            if probe:
                raise PaginationLimitExceeded(
                    "La consulta supera el límite seguro de "
                    + format(max_rows, ",")
                    + " filas. Reduce el período o consulta los datos por páginas."
                )
            return rows

        requested = min(page_size, remaining)
        response = query.range(offset, offset + requested - 1).execute()
        page = getattr(response, "data", None) or []
        if not isinstance(page, list) or len(page) > requested:
            raise ValueError("Supabase devolvió una página no válida.")
        rows.extend(page)
        if len(page) < requested:
            return rows
        offset += len(page)
