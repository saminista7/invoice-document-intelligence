"""Pull invoice fields out of document text.

Two extractors produce the same shape of result:

* `rules`: label-based patterns ("Invoice No", "Bill To", "Total"). Fast, free, predictable.
* `llm`: a language model reading the text (see app/pipeline/llm.py). Better on unusual layouts.

Whatever produces a value, it then has to pass the grounding check: the value must
actually appear in the document text. If it does not, it is dropped and the field is
marked for review. This is what stops the system from inventing numbers.
"""

import logging
import re

import pandas as pd

from ..config import settings
from .normalize import detect_currency, norm_text, parse_amount, parse_date, space_out

log = logging.getLogger(__name__)

FIELDS = [
    "invoice_number",
    "invoice_date",
    "supplier_name",
    "customer_name",
    "subtotal",
    "tax",
    "total",
    "currency",
]
MONEY_FIELDS = ("subtotal", "tax", "total")

DATE_RE = (
    r"\d{4}-\d{1,2}-\d{1,2}"
    r"|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}"
    r"|\d{1,2}(?:st|nd|rd|th)?\s*[A-Za-z]{3,9}\.?,?\s*\d{4}"
    r"|[A-Za-z]{3,9}\.?\s*\d{1,2}(?:st|nd|rd|th)?,?\s*\d{4}"
)
AMOUNT_RE = r"\d{1,3}(?:[,.]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"


def empty_result() -> dict:
    return {**{f: None for f in FIELDS}, "line_items": [], "confidence": {}}


# ---------------------------------------------------------------- rules

def extract_rules(text: str) -> dict:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    out = empty_result()
    conf = out["confidence"]

    def put(field, value, score):
        if field in ("supplier_name", "customer_name") and value:
            value = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", value)  # OCR glue: "HarborElectrical" -> "Harbor Electrical"
        if value not in (None, "") and out[field] is None:
            out[field] = value
            conf[field] = score

    # Invoice number: "Invoice No: INV-001", "Invoice #INV-001", "Bill No. 4471"
    m = re.search(
        r"(?:invoice|inv|bill)\s*(?:no\.?|number|num|#|id)\s*[:#.\-]?\s*([A-Z0-9][A-Z0-9\-/_.]{1,30})",
        text,
        re.I,
    )
    if m and re.search(r"\d", m.group(1)):
        put("invoice_number", m.group(1).rstrip(".-/"), 0.9)

    # Invoice date: prefer a part of a line that names the invoice/issue date, never the due date.
    parts = [p for ln in lines for p in _segments(ln)]
    for pattern, score in ((r"(?:invoice|issue|bill)\s*date|date\s*of\s*issue", 0.9), (r"date", 0.7)):
        for part in parts:
            if re.search(pattern, part, re.I) and not re.search(r"due|delivery|order|update", part, re.I):
                d = re.search(DATE_RE, space_out(part))
                if d and parse_date(d.group(0)):
                    put("invoice_date", parse_date(d.group(0)), score)
                    break
        if out["invoice_date"]:
            break

    # Supplier: a labelled value first, otherwise the company name at the top of the letterhead.
    supplier = _labelled_value(lines, r"(?:from|supplier|seller|vendor|billed\s*by)")
    if supplier:
        put("supplier_name", supplier, 0.85)
    else:
        for part in [p for ln in lines[:3] for p in _segments(ln)]:
            if not re.search(r"invoice|receipt|bill|date|page|road|street|@|\d", part, re.I) and len(part) > 2:
                put("supplier_name", part, 0.6)
                break

    customer = _labelled_value(lines, r"(?:bill(?:ed)?\s*to|customer|sold\s*to|client|buyer)")
    put("customer_name", customer, 0.85)

    put("subtotal", _amount_after_label(lines, r"sub\s*-?\s*total|net\s*amount|amount\s*before\s*tax"), 0.9)
    put(
        "tax",
        _amount_after_label(
            lines, r"(?<![a-z])(?:tax|vat|gst)(?![a-z])", exclude=r"tax\s*(?:id|no\b|number|rate\b)|vat\s*(?:reg|no\b)"
        ),
        0.85,
    )
    put(
        "total",
        _amount_after_label(lines, r"grand\s*total|total\s*due|amount\s*due|balance\s*due|total\s*amount|invoice\s*total")
        or _amount_after_label(lines, r"(?<!sub)(?<!sub )(?<!sub-)total", exclude=r"sub\s*-?\s*total"),
        0.9,
    )
    put("currency", detect_currency(text), 0.8)

    out["line_items"] = _line_items(lines)
    if out["line_items"]:
        conf["line_items"] = 0.8
    return out


OTHER_LABEL = re.compile(r"^(?:invoice|date|due|total|tax|vat|sub|amount|currency|page|qty|description)", re.I)


def _segments(line: str) -> list[str]:
    """Columns on a line are separated by 3+ spaces (both in PDF text and in our OCR output)."""
    return [s.strip() for s in re.split(r"\s{3,}", line) if s.strip()]


def _labelled_value(lines: list[str], label: str) -> str | None:
    """Value after 'Label:' in the same column, or on the next line if the label stands alone.

    A two-column header often puts 'Bill To:' and 'Invoice Date: ...' on one line, so a
    value that is itself another label is ignored.
    """
    for i, ln in enumerate(lines):
        for seg in _segments(ln):
            m = re.match(rf"^{label}\s*[:\-]?\s*(.*)$", seg, re.I)
            if not m:
                continue
            value = m.group(1).strip(" :")
            if not value and i + 1 < len(lines):
                value = next((s for s in _segments(lines[i + 1]) if not OTHER_LABEL.match(s)), "")
            if value and not OTHER_LABEL.match(value) and not re.fullmatch(r"[\d\W]+", value):
                return value[:255]
    return None


def _amount_after_label(lines: list[str], label: str, exclude: str | None = None) -> float | None:
    for i, ln in enumerate(lines):
        if not re.search(label, ln, re.I) or (exclude and re.search(exclude, ln, re.I)):
            continue
        rest = re.split(label, ln, maxsplit=1, flags=re.I)[-1]
        rest = re.sub(r"\(?\d+(?:\.\d+)?\s*%\)?", " ", rest)  # drop "15%" so it is not read as the amount
        amounts = re.findall(AMOUNT_RE, rest)
        if not amounts and i + 1 < len(lines):
            amounts = re.findall(AMOUNT_RE, re.sub(r"\d+(?:\.\d+)?\s*%", " ", lines[i + 1]))
        if amounts:
            return parse_amount(amounts[-1])
    return None


def _line_items(lines: list[str]) -> list[dict]:
    items = []
    start = None
    for i, ln in enumerate(lines):
        low = ln.lower()
        if re.search(r"descr|item|product|service|particular", low) and re.search(r"qty|quantity", low):
            start = i + 1
            break
    if start is None:
        return items
    row = re.compile(rf"^(.+?)\s+(\d+(?:\.\d+)?)\s+[^\d\s]?\s?({AMOUNT_RE})\s+[^\d\s]?\s?({AMOUNT_RE})$")
    for ln in lines[start:]:
        if re.search(r"sub\s*-?\s*total|\btotal\b|\btax\b|\bvat\b", ln, re.I):
            break
        m = row.match(ln)
        if m:
            items.append(
                {
                    "description": m.group(1).strip(),
                    "quantity": float(m.group(2)),
                    "unit_price": parse_amount(m.group(3)),
                    "amount": parse_amount(m.group(4)),
                }
            )
    return items


# ---------------------------------------------------------------- grounding

def ground(result: dict, text: str) -> dict:
    """Drop any value that cannot be found in the source text."""
    flat = norm_text(text)
    amounts = {parse_amount(a) for a in re.findall(AMOUNT_RE, text)}
    dates = {parse_date(d) for d in re.findall(DATE_RE, space_out(text))}
    ungrounded = []

    for field in ("invoice_number", "supplier_name", "customer_name"):
        value = result.get(field)
        if value and norm_text(value) not in flat:
            ungrounded.append(field)
            result[field] = None
    for field in MONEY_FIELDS:
        value = result.get(field)
        if value is not None and value not in amounts:
            ungrounded.append(field)
            result[field] = None
    if result.get("invoice_date") and result["invoice_date"] not in dates:
        ungrounded.append("invoice_date")
        result["invoice_date"] = None

    kept = [li for li in result.get("line_items") or [] if li.get("amount") is None or li["amount"] in amounts]
    if len(kept) != len(result.get("line_items") or []):
        ungrounded.append("line_items")
    result["line_items"] = kept

    for field in ungrounded:
        result["confidence"].pop(field, None)
    if ungrounded:
        result["confidence"]["_ungrounded"] = ungrounded
    return result


# ---------------------------------------------------------------- main entry

def extract(text: str) -> tuple[dict, str]:
    """Return (result, method). The LLM is used when configured, rules fill any gaps."""
    rules = ground(extract_rules(text), text)
    if settings.llm_provider in ("", "none"):
        return rules, "rules"

    from .llm import LLMError, extract_with_llm

    try:
        llm = ground(extract_with_llm(text), text)
    except LLMError as exc:
        log.warning("LLM extraction failed, using rules: %s", exc)
        return rules, "rules"

    for field in FIELDS:
        if llm[field] is None and rules[field] is not None:
            llm[field] = rules[field]
            llm["confidence"][field] = min(rules["confidence"].get(field, 0.5), 0.6)
    if not llm["line_items"] and rules["line_items"]:
        llm["line_items"] = rules["line_items"]
    return llm, "llm"


# ---------------------------------------------------------------- spreadsheets

COLUMN_NAMES = {
    "invoice_number": ["invoice number", "invoice no", "invoice #", "invoice num", "inv no", "invoice id", "bill no", "invoice"],
    "invoice_date": ["invoice date", "issue date", "bill date", "date"],
    "supplier_name": ["supplier name", "vendor name", "supplier", "vendor", "seller", "from"],
    "customer_name": ["customer name", "client name", "customer", "client", "buyer", "bill to"],
    "subtotal": ["subtotal", "sub total", "net amount", "net", "amount before tax"],
    "tax": ["tax amount", "vat amount", "tax", "vat", "gst"],
    "total": ["grand total", "total amount", "amount due", "invoice total", "total", "gross amount", "amount"],
    "currency": ["currency", "ccy", "cur"],
}


def map_columns(columns: list[str]) -> dict[str, str]:
    """Match spreadsheet headers to invoice fields: exact names first, then partial ones."""
    mapping: dict[str, str] = {}
    normalized = {c: re.sub(r"[^a-z# ]", "", str(c).lower()).strip() for c in columns}
    for exact in (True, False):
        for field, names in COLUMN_NAMES.items():
            if field in mapping:
                continue
            for name in names:
                hit = next(
                    (
                        c
                        for c, n in normalized.items()
                        if c not in mapping.values() and (n == name if exact else name in n)
                    ),
                    None,
                )
                if hit:
                    mapping[field] = hit
                    break
    return mapping


def extract_table(df: pd.DataFrame) -> list[tuple[int, dict]]:
    """One invoice per row, if the sheet has invoice columns. Returns [(row_number, result)]."""
    mapping = map_columns(list(df.columns))
    if "invoice_number" not in mapping or not ({"total", "subtotal"} & mapping.keys()):
        return []
    rows = []
    for idx, row in df.iterrows():
        out = empty_result()
        raw = {f: row[c] for f, c in mapping.items()}
        if pd.isna(raw.get("invoice_number")):
            continue
        out["invoice_number"] = str(raw["invoice_number"]).strip()
        out["invoice_date"] = parse_date(raw.get("invoice_date")) if not pd.isna(raw.get("invoice_date")) else None
        for f in ("supplier_name", "customer_name"):
            v = raw.get(f)
            out[f] = str(v).strip() if v is not None and not pd.isna(v) else None
        for f in MONEY_FIELDS:
            out[f] = parse_amount(raw.get(f)) if raw.get(f) is not None and not pd.isna(raw.get(f)) else None
        cur = raw.get("currency")
        out["currency"] = str(cur).strip().upper()[:3] if cur is not None and not pd.isna(cur) else None
        out["confidence"] = {f: 1.0 for f in FIELDS if out[f] is not None}
        rows.append((int(idx) + 2, out))  # +2: header row, and humans count from 1
    return rows
