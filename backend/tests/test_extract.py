import pandas as pd

from app.config import settings
from app.pipeline import llm
from app.pipeline.extract import extract, extract_rules, extract_table, ground
from app.pipeline.segment import split_invoices
from app.pipeline.loaders import Page

LAYOUT_A = """Harbor Electrical Works                 INVOICE
12 Commerce Road, Dhaka 1212  | accounts@example.com
                       Invoice No: INV-2026-1000
                    Invoice Date: 15 August 2026
                    Due Date: 14 September 2026
Bill To:
Sunrise Hospital
Description              Qty    Unit Price    Amount
Office chair              2      228.72       457.44
Delivery charge           2      41.94        83.88
                 Subtotal          $541.32
                 Tax (7.5%)        $40.60
                 Total             $581.92
"""

# What OCR typically returns: spaces dropped, columns joined with wide gaps.
OCR_B = """TAXINVOICE
Supplier:DeltaPackaging Industries
Invoice#:INV-2026-1002
Dateof issue:29/10/2026
Customer:KingswayPharma
Currency:EUR
Description   Qty   Unit Price   Amount
A4 copy paper (box)   3   25.82   77.46
Electrical wiringrepair   3   243.83   731.49
Netamount   EUR808.95
VAT10%   EUR80.90
AmountDue   EUR889.85
"""


def test_rules_on_a_digital_invoice():
    r = extract_rules(LAYOUT_A)
    assert r["invoice_number"] == "INV-2026-1000"
    assert r["invoice_date"] == "2026-08-15"  # not the due date
    assert r["supplier_name"] == "Harbor Electrical Works"
    assert r["customer_name"] == "Sunrise Hospital"
    assert (r["subtotal"], r["tax"], r["total"]) == (541.32, 40.60, 581.92)  # tax is not the 7.5%
    assert r["currency"] == "USD"
    assert [li["amount"] for li in r["line_items"]] == [457.44, 83.88]


def test_rules_on_ocr_text_without_spaces():
    r = extract_rules(OCR_B)
    assert r["invoice_number"] == "INV-2026-1002"
    assert r["invoice_date"] == "2026-10-29"
    assert r["supplier_name"] == "Delta Packaging Industries"  # words split again
    assert r["customer_name"] == "Kingsway Pharma"
    assert (r["subtotal"], r["tax"], r["total"]) == (808.95, 80.90, 889.85)
    assert r["currency"] == "EUR"
    assert len(r["line_items"]) == 2


def test_missing_values_stay_empty():
    r = extract_rules("Some letter\nwith no invoice details at all")
    assert r["invoice_number"] is None and r["total"] is None


def test_grounding_drops_values_that_are_not_in_the_text():
    result = extract_rules(LAYOUT_A)
    result["total"] = 999.99  # an invented number
    result["supplier_name"] = "Acme Corp"  # an invented name
    grounded = ground(result, LAYOUT_A)
    assert grounded["total"] is None
    assert grounded["supplier_name"] is None
    assert set(grounded["confidence"]["_ungrounded"]) == {"total", "supplier_name"}


def test_llm_answer_is_grounded_and_gaps_filled_from_rules(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(
        llm,
        "_gemini",
        lambda text: {
            "invoice_number": "INV-2026-1000",
            "invoice_date": "2026-08-15",
            "supplier_name": "Harbor Electrical Works",
            "customer_name": None,  # the model missed it
            "subtotal": 541.32,
            "tax": 40.60,
            "total": 600.00,  # hallucinated
            "currency": "USD",
            "line_items": [],
        },
    )
    result, method = extract(LAYOUT_A)
    assert method == "llm"
    assert result["customer_name"] == "Sunrise Hospital"  # filled in by the rules
    assert result["total"] == 581.92  # the invented 600.00 was rejected, the real one kept
    assert "total" in result["confidence"]["_ungrounded"]


def test_llm_failure_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")

    def boom(text):
        raise llm.LLMError("503 overloaded")

    monkeypatch.setattr(llm, "_gemini", boom)
    result, method = extract(LAYOUT_A)
    assert method == "rules"
    assert result["total"] == 581.92


def test_spreadsheet_columns_are_matched_by_name():
    df = pd.DataFrame(
        [{"Inv No": "A-1", "Bill Date": "2026-01-02", "Vendor Name": "X Ltd", "Net": "100", "VAT": "15", "Grand Total": "115"}]
    )
    (row, result), = extract_table(df)
    assert row == 2
    assert result["invoice_number"] == "A-1"
    assert result["supplier_name"] == "X Ltd"
    assert (result["subtotal"], result["tax"], result["total"]) == (100.0, 15.0, 115.0)


def test_sheet_without_invoice_columns_is_ignored():
    assert extract_table(pd.DataFrame([{"Note": "hello"}])) == []


def test_batch_pdf_is_split_into_invoices():
    pages = [
        Page(1, "Invoice No: A-100\nTotal 10.00"),
        Page(2, "Terms and conditions, continued"),
        Page(3, "Invoice No: A-101\nTotal 20.00"),
    ]
    groups = split_invoices(pages)
    assert [g[0] for g in groups] == [[1, 2], [3]]
