"""Helpers for header normalization, value parsing, and safe masking."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Optional


_WHITESPACE_RE = re.compile(r"\s+")
_COMMON_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d.%m.%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
)
_ISO_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def normalize_header_whitespace(value: Any) -> str:
    """Trim surrounding whitespace and collapse internal runs."""
    if value is None:
        return ""
    text = str(value).replace("\u00a0", " ")
    return _WHITESPACE_RE.sub(" ", text).strip()


def header_comparison_key(value: str) -> str:
    """Normalized key used only for harmless whitespace/case comparison."""
    return normalize_header_whitespace(value).lower()


def is_empty_value(value: Any) -> bool:
    """Return True if a cell value is missing or blank whitespace."""
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def is_empty_row(row: tuple[Any, ...]) -> bool:
    """Return True when every cell in a row tuple is empty."""
    for cell in row:
        if not is_empty_value(cell):
            return False
    return True


def parse_valid_date(value: Any) -> Optional[date]:
    """Parse an Excel date/datetime or strict unambiguous string date."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, bool) or isinstance(value, (int, float, Decimal)):
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        for fmt in _COMMON_DATE_FORMATS:
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        return None
    return None


def parse_decimal(value: Any) -> Optional[Decimal]:
    """Parse numeric values cleanly into Decimal without accepting booleans."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return Decimal(str(value))
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "")
        if not cleaned:
            return None
        try:
            dec = Decimal(cleaned)
            return dec if dec.is_finite() else None
        except InvalidOperation:
            return None
    return None


def is_valid_currency_code(value: Any) -> bool:
    """Check 3-letter uppercase alphabetic currency code format."""
    if not isinstance(value, str):
        return False
    return bool(_ISO_CURRENCY_RE.match(value.strip()))


def safe_display_value(value: Any, max_len: int = 80) -> Optional[str]:
    """Convert cell value to a safe, bounded string for report display."""
    if value is None:
        return None
    if isinstance(value, datetime):
        text = value.date().isoformat() if value.time() == datetime.min.time() else value.isoformat(sep=" ")
    elif isinstance(value, date):
        text = value.isoformat()
    else:
        text = str(value).replace("\r", " ").replace("\n", " ").strip()
    if len(text) > max_len:
        return f"{text[:max_len - 3]}..."
    return text


def mask_sample_value(value: Any, max_len: int = 32) -> str:
    """Mask sensitive characters before sending format examples to an LLM.

    Preserves rough data shape (letters/digits/separators) without leaking raw PII.
    """
    if value is None:
        return "<empty>"
    if isinstance(value, (datetime, date)):
        return "YYYY-MM-DD"
    if isinstance(value, bool):
        return "<bool>"
    if isinstance(value, (int, float, Decimal)):
        s = str(value)
        return re.sub(r"\d", "9", s)[:max_len]
    text = str(value).strip()
    if not text:
        return "<empty>"
    if len(text) == 3 and text.isalpha() and text.isupper():
        return "AAA"
    # Preserve short prefix if formatted like CODE-1234, otherwise mask letters & digits
    masked_chars: list[str] = []
    for ch in text[:max_len]:
        if ch.isdigit():
            masked_chars.append("9")
        elif ch.isalpha():
            masked_chars.append("A" if ch.isupper() else "a")
        else:
            masked_chars.append(ch)
    result = "".join(masked_chars)
    if len(text) > max_len:
        result += "..."
    return result
