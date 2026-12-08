"""Business rules that decide whether an invoice can be trusted or needs a person to look at it."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Document, Invoice, ValidationIssue
from .normalize import norm_invoice_number, norm_text, parse_date

REQUIRED = ("invoice_number", "total")
EXPECTED = ("invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "currency")
LOW_CONFIDENCE = 0.6


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= settings.money_tolerance


def _money(v: float) -> str:
    return f"{v:,.2f}"


def check_invoice(inv: Invoice) -> list[dict]:
    """Rules that only need the invoice itself."""
    issues = []

    def add(code, field, severity, message):
        issues.append({"code": code, "field": field, "severity": severity, "message": message})

    for f in REQUIRED:
        if getattr(inv, f) in (None, ""):
            add("missing_field", f, "error", f"{f.replace('_', ' ').capitalize()} was not found")
    for f in EXPECTED:
        if getattr(inv, f) in (None, ""):
            add("missing_field", f, "warning", f"{f.replace('_', ' ').capitalize()} was not found")

    for f in ("subtotal", "tax", "total"):
        v = getattr(inv, f)
        if v is not None and v < 0:
            add("invalid_value", f, "error", f"{f.capitalize()} is negative ({_money(v)})")
    if inv.total is not None and inv.total == 0:
        add("invalid_value", "total", "error", "Total is zero")
    if inv.tax is not None and inv.subtotal and inv.tax > inv.subtotal:
        add("invalid_value", "tax", "warning", "Tax is larger than the subtotal")

    if inv.invoice_date:
        parsed = parse_date(inv.invoice_date)
        if not parsed:
            add("invalid_value", "invoice_date", "error", f"'{inv.invoice_date}' is not a valid date")
        elif date.fromisoformat(parsed) > date.today() + timedelta(days=1):
            add("invalid_value", "invoice_date", "warning", f"Invoice date {parsed} is in the future")

    # Subtotal + tax should equal total.
    if None not in (inv.subtotal, inv.tax, inv.total):
        expected = inv.subtotal + inv.tax
        if not _close(expected, inv.total):
            add(
                "total_mismatch",
                "total",
                "error",
                f"Subtotal {_money(inv.subtotal)} + tax {_money(inv.tax)} = {_money(expected)}, "
                f"but the total says {_money(inv.total)}",
            )

    # Line items should add up to the subtotal (or to the total when there is no subtotal).
    amounts = [li.get("amount") for li in inv.line_items or [] if li.get("amount") is not None]
    if amounts:
        line_sum = round(sum(amounts), 2)
        target_field = "subtotal" if inv.subtotal is not None else "total"
        target = getattr(inv, target_field)
        if target is not None and not _close(line_sum, target):
            add(
                "line_items_mismatch",
                target_field,
                "error",
                f"Line items add up to {_money(line_sum)}, but the {target_field} is {_money(target)}",
            )
    for i, li in enumerate(inv.line_items or [], start=1):
        q, p, a = li.get("quantity"), li.get("unit_price"), li.get("amount")
        if None not in (q, p, a) and not _close(round(q * p, 2), a):
            add("line_item_math", "line_items", "warning", f"Line {i}: {q:g} x {_money(p)} is not {_money(a)}")

    conf = inv.confidence or {}
    for f in conf.get("_ungrounded", []):
        add("ungrounded", f, "warning", f"The value read for {f.replace('_', ' ')} is not in the document, so it was left empty")
    for f, score in conf.items():
        if not f.startswith("_") and isinstance(score, (int, float)) and score < LOW_CONFIDENCE:
            add("low_confidence", f, "warning", f"Low confidence for {f.replace('_', ' ')} ({score:.0%})")
    return issues


def find_duplicates(session: Session, inv: Invoice) -> list[Invoice]:
    """The same invoice (number + supplier) already seen in another document.

    A row in a spreadsheet ledger that matches a PDF invoice is not a duplicate; that is
    the normal case for cross verification. So ledger rows are only compared with ledger rows,
    and documents with documents.
    """
    if not inv.invoice_key:
        return []
    is_table = inv.method == "table"
    others = session.scalars(
        select(Invoice).where(
            Invoice.invoice_key == inv.invoice_key,
            Invoice.id != inv.id,
            Invoice.document_id != inv.document_id,
        )
    ).all()
    return [
        other
        for other in others
        if (other.method == "table") == is_table
        and not (
            inv.supplier_name
            and other.supplier_name
            and norm_text(inv.supplier_name) != norm_text(other.supplier_name)
        )
    ]


def _duplicate_issue(inv: Invoice, other: Invoice) -> dict:
    return {
        "code": "duplicate_invoice",
        "field": "invoice_number",
        "severity": "error",
        "message": f"Invoice {inv.invoice_number} also appears in document #{other.document_id} ({other.document.filename})",
    }


def validate(session: Session, inv: Invoice, doc: Document) -> None:
    """Replace the invoice's issues with a fresh set and update its review flag.

    Duplicates are flagged on both sides: the earlier copy is just as likely to be the wrong one.
    """
    inv.invoice_key = norm_invoice_number(inv.invoice_number) or None
    session.flush()
    duplicates = find_duplicates(session, inv)
    issues = check_invoice(inv) + [_duplicate_issue(inv, other) for other in duplicates]
    for other in duplicates:
        if not any(i.code == "duplicate_invoice" and f"#{doc.id} " in i.message for i in other.issues):
            other.issues.append(ValidationIssue(**_duplicate_issue(other, inv)))
            other.needs_review = True
            if other.document.status == "done":
                other.document.status = "needs_review"

    same_file = session.scalars(
        select(Document).where(Document.sha256 == doc.sha256, Document.id != doc.id)
    ).first()
    if same_file:
        issues.append(
            {
                "code": "duplicate_file",
                "field": None,
                "severity": "warning",
                "message": f"The same file was already uploaded as document #{same_file.id}",
            }
        )

    inv.issues.clear()
    for i in issues:
        inv.issues.append(ValidationIssue(**i))
    inv.needs_review = any(i["severity"] == "error" or i["code"] in ("missing_field", "ungrounded") for i in issues)


def cross_check(session: Session) -> list[dict]:
    """Compare invoices with the same number across different documents.

    Covers the two checks the business does by hand: PDF against PDF, and PDF against an
    Excel or CSV ledger. Returns one entry per invoice number that disagrees somewhere.
    """
    invoices = session.scalars(select(Invoice).where(Invoice.invoice_key.is_not(None))).all()
    groups: dict[str, list[Invoice]] = {}
    for inv in invoices:
        groups.setdefault(inv.invoice_key, []).append(inv)

    report = []
    for key, group in groups.items():
        if len({i.document_id for i in group}) < 2:
            continue
        differences = []
        for field in ("total", "subtotal", "tax", "invoice_date", "supplier_name", "currency"):
            values = {}
            for inv in group:
                v = getattr(inv, field)
                if v is None:
                    continue
                k = round(v, 2) if isinstance(v, float) else (norm_text(v) if field == "supplier_name" else v)
                values.setdefault(k, []).append(inv)
            if field in ("total", "subtotal", "tax") and len(values) > 1:
                nums = sorted(values)
                if all(_close(nums[0], n) for n in nums):
                    continue
            if len(values) > 1:
                differences.append(
                    {
                        "field": field,
                        "values": [
                            {"value": getattr(v[0], field), "documents": [i.document_id for i in v]}
                            for v in values.values()
                        ],
                    }
                )
        report.append(
            {
                "invoice_number": group[0].invoice_number,
                "sources": [
                    {
                        "invoice_id": i.id,
                        "document_id": i.document_id,
                        "filename": i.document.filename,
                        "file_type": i.document.file_type,
                        "source_ref": i.source_ref,
                    }
                    for i in group
                ],
                "status": "mismatch" if differences else "match",
                "differences": differences,
            }
        )
    report.sort(key=lambda r: (r["status"] != "mismatch", r["invoice_number"] or ""))
    return report
