"""Small helpers to turn messy strings into clean values."""

import re
from datetime import date

from dateutil import parser as dateparser

CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "৳": "BDT", "₹": "INR", "¥": "JPY"}
CURRENCY_CODES = {"USD", "EUR", "GBP", "BDT", "INR", "JPY", "CAD", "AUD", "SGD", "AED", "SAR", "CHF", "CNY", "MYR"}
CURRENCY_WORDS = {"TK": "BDT", "TAKA": "BDT", "RS": "INR", "DOLLARS": "USD", "EUROS": "EUR"}


def parse_amount(value) -> float | None:
    """'1,234.50', '$ 1.234,50', '(120.00)', 1234.5 -> float. None if it is not a number."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return None if value != value else round(float(value), 2)  # NaN check
    s = str(value).strip()
    if not s:
        return None
    negative = s.startswith("(") and s.endswith(")") or s.startswith("-")
    s = re.sub(r"[^\d.,]", "", s)
    if not s or not re.search(r"\d", s):
        return None
    # Work out which character is the decimal separator.
    # OCR often reads a thousands comma as a dot: "10.789.38" means 10789.38.
    if s.count(".") > 1 and "," not in s:
        head, _, tail = s.rpartition(".")
        s = head.replace(".", "") + "." + tail
    elif "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = s.replace(",", ".") if len(tail) == 2 and head.count(",") == 0 else s.replace(",", "")
    try:
        number = float(s)
    except ValueError:
        return None
    return round(-number if negative else number, 2)


def parse_date(value) -> str | None:
    """Return an ISO date (yyyy-mm-dd) or None. Day-first is assumed for ambiguous dates."""
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()[:10]
    s = space_out(str(value).strip())
    if not s or len(s) > 40:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", s):
        s = s[:10]
    try:
        parsed = dateparser.parse(s, dayfirst=not re.match(r"\d{4}", s), fuzzy=False)
    except (ValueError, OverflowError):
        return None
    if not 1990 <= parsed.year <= 2100:
        return None
    return parsed.date().isoformat()


def space_out(s: str) -> str:
    """OCR often drops spaces: '27October2026' -> '27 October 2026', 'DatedJune' -> 'Dated June'."""
    return re.sub(r"(?<=\d)(?=[A-Za-z])|(?<=[A-Za-z])(?=\d)|(?<=[a-z])(?=[A-Z])", " ", s)


def detect_currency(text: str) -> str | None:
    upper = text.upper()
    for code in CURRENCY_CODES:
        if re.search(rf"(?<![A-Z]){code}(?![A-Z])", upper):
            return code
    for word, code in CURRENCY_WORDS.items():
        if re.search(rf"\b{word}\b\.?\s*\d", upper):
            return code
    for symbol, code in CURRENCY_SYMBOLS.items():
        if symbol in text:
            return code
    return None


def norm_text(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def norm_invoice_number(s: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())
