"""Locale-tolerant numeric parsing and stable display helpers."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


def parse_localized_decimal(value: Any, label: str = "El valor") -> Decimal:
    """Parse numbers using comma grouping and dot decimals, plus common EU notation.

    Accepted examples: 1,000 -> 1000; 1.50 -> 1.50; 1,5 -> 1.5;
    1,000.50 -> 1000.50; 1.000,50 -> 1000.50.
    """
    raw = str(value if value is not None else "").strip()
    if not raw:
        raise ValueError(f"{label} debe ser un número válido.")
    raw = raw.replace("$", "").replace("USD", "").replace("usd", "")
    raw = raw.replace(" ", "").replace("\u00a0", "")
    if raw.count(",") and raw.count("."):
        decimal_sep = "," if raw.rfind(",") > raw.rfind(".") else "."
        thousands_sep = "." if decimal_sep == "," else ","
        normalized = raw.replace(thousands_sep, "").replace(decimal_sep, ".")
    elif "," in raw:
        parts = raw.split(",")
        if len(parts) > 2:
            if all(len(part) == 3 for part in parts[1:]):
                normalized = "".join(parts)
            else:
                raise ValueError(f"{label} tiene separadores inválidos.")
        elif len(parts[1]) == 3 and parts[0].lstrip("+-").isdigit():
            normalized = "".join(parts)
        else:
            normalized = ".".join(parts)
    else:
        normalized = raw
    try:
        number = Decimal(normalized)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{label} debe ser un número válido.") from None
    if not number.is_finite():
        raise ValueError(f"{label} debe ser un número válido.")
    return number


def format_decimal(value: Any, max_decimals: int = 4) -> str:
    """Format a Decimal with comma thousands and dot decimal separators."""
    number = Decimal(str(value))
    rendered = f"{number:,.{max_decimals}f}"
    return rendered.rstrip("0").rstrip(".") if "." in rendered else rendered
