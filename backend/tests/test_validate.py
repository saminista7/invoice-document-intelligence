from app.db import SessionLocal
from app.models import Document, Invoice
from app.pipeline.validate import check_invoice, cross_check, validate


def make(**kw):
    base = dict(
        invoice_number="INV-1",
        invoice_date="2026-03-01",
        supplier_name="Apex IT Solutions",
        customer_name="Unity Bank",
        subtotal=100.0,
        tax=15.0,
        total=115.0,
        currency="USD",
        line_items=[{"description": "x", "quantity": 2, "unit_price": 50.0, "amount": 100.0}],
        confidence={},
        method="rules",
    )
    base.update(kw)
    return Invoice(**base)


def codes(inv):
    return {i["code"] for i in check_invoice(inv)}


def test_clean_invoice_has_no_issues():
    assert check_invoice(make()) == []


def test_total_must_equal_subtotal_plus_tax():
    assert "total_mismatch" in codes(make(total=120.0))


def test_rounding_is_tolerated():
    assert "total_mismatch" not in codes(make(total=115.01))


def test_line_items_must_add_up():
    assert "line_items_mismatch" in codes(make(subtotal=90.0, total=105.0))


def test_line_item_math():
    inv = make(line_items=[{"description": "x", "quantity": 3, "unit_price": 50.0, "amount": 100.0}])
    assert "line_item_math" in codes(inv)


def test_missing_and_invalid_values():
    found = codes(make(invoice_number=None, total=-5.0, subtotal=None, tax=None, line_items=[]))
    assert {"missing_field", "invalid_value"} <= found


def test_future_date_is_a_warning():
    assert "invalid_value" in codes(make(invoice_date="2099-01-01"))


def _doc(session, name, sha):
    doc = Document(filename=name, stored_path=name, file_type="pdf", sha256=sha, size_bytes=1)
    session.add(doc)
    session.flush()
    return doc


def test_duplicates_are_flagged_on_both_copies():
    s = SessionLocal()
    d1, d2 = _doc(s, "a.pdf", "1"), _doc(s, "b.pdf", "2")
    first = make(document=d1)
    s.add(first)
    validate(s, first, d1)
    second = make(document=d2, invoice_number="INV 1")  # same number, written differently
    s.add(second)
    validate(s, second, d2)
    assert first.needs_review and second.needs_review
    assert any(i.code == "duplicate_invoice" for i in first.issues)
    s.close()


def test_ledger_row_matching_a_pdf_is_not_a_duplicate():
    s = SessionLocal()
    d1, d2 = _doc(s, "a.pdf", "1"), _doc(s, "ledger.xlsx", "2")
    pdf_inv = make(document=d1)
    s.add(pdf_inv)
    validate(s, pdf_inv, d1)
    row = make(document=d2, method="table", line_items=[])
    s.add(row)
    validate(s, row, d2)
    assert not any(i.code == "duplicate_invoice" for i in row.issues)
    s.close()


def test_cross_check_finds_ledger_disagreement():
    s = SessionLocal()
    d1, d2 = _doc(s, "a.pdf", "1"), _doc(s, "ledger.xlsx", "2")
    for inv, doc in ((make(document=d1), d1), (make(document=d2, method="table", total=215.0, line_items=[]), d2)):
        s.add(inv)
        validate(s, inv, doc)
    s.commit()
    (item,) = cross_check(s)
    assert item["status"] == "mismatch"
    assert item["differences"][0]["field"] == "total"
    s.close()
