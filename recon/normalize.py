"""Parse and compare single values. Numbers are Decimal, never float."""
import re
from datetime import date
from decimal import Decimal

_NUM = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def norm_text(value, trim=True, casefold=False):
    """Normalize text. Blank text becomes None."""
    if value is None:
        return None
    if trim:
        value = value.strip()
    if casefold:
        value = value.casefold()
    return value or None


def norm_key(value, casefold=False):
    """Key text is always trimmed."""
    return norm_text(value, True, casefold)


def parse_number(value):
    """Return a Decimal, or None for blank. Raise ValueError when not a plain number."""
    if value is None or not value.strip():
        return None
    text = value.strip()
    if "," in text:
        raise ValueError(f"thousands separator not allowed: {value!r}")
    if not _NUM.fullmatch(text):
        raise ValueError(f"not a number: {value!r}")
    return Decimal(text)


def parse_date(value):
    """Return a date from YYYY-MM-DD, or None for blank."""
    if value is None or not value.strip():
        return None
    text = value.strip()
    if not _DATE.fullmatch(text):
        raise ValueError(f"not an ISO date: {value!r}")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"not a valid date: {value!r}")


def typed(value, kind, trim=True, casefold=False):
    if kind == "number":
        return parse_number(value)
    if kind == "date":
        return parse_date(value)
    return norm_text(value, trim, casefold)


def number_equal(left, right, abs_tol=Decimal(0), rel_tol=Decimal(0)):
    """Return (ok, diff). Both None is equal; one None is a difference."""
    if left is None and right is None:
        return True, None
    if left is None or right is None:
        return False, None
    diff = left - right
    ok = abs(diff) <= abs_tol or abs(diff) <= rel_tol * max(abs(left), abs(right))
    return ok, diff


def values_equal(left, right, col):
    """Compare two typed values with the column config. Return (ok, diff)."""
    if col.type == "number":
        return number_equal(left, right, col.abs_tol, col.rel_tol)
    return left == right, None
