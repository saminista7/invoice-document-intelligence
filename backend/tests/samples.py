"""Small sample files for tests, built with the same code as the evaluation dataset."""

import io
import random

import pandas as pd

from make_dataset import images_to_pdf, make_invoice, pdf_bytes, scan


def invoice(n=1, layout="a", **overrides):
    inv = make_invoice(random.Random(n), n)
    inv["layout"] = layout
    inv.update(overrides)
    return inv


def digital_pdf(inv) -> bytes:
    return pdf_bytes([inv])


def scanned_pdf(inv) -> bytes:
    return images_to_pdf(scan(pdf_bytes([inv]), random.Random(1), 150, 6.0, 0.5))


def png(inv, angle=0.5) -> bytes:
    img = scan(pdf_bytes([inv]), random.Random(2), 150, 6.0, angle)[0]
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def tiff_two_pages(inv1, inv2) -> bytes:
    pages = scan(pdf_bytes([inv1, inv2]), random.Random(3), 130, 5.0, 0)
    buf = io.BytesIO()
    pages[0].save(buf, format="TIFF", save_all=True, append_images=pages[1:])
    return buf.getvalue()


def ledger_rows(invoices):
    return [
        {
            "Invoice No": i["invoice_number"],
            "Invoice Date": i["invoice_date"],
            "Supplier": i["supplier_name"],
            "Customer": i["customer_name"],
            "Subtotal": i["subtotal"],
            "VAT": i["tax"],
            "Total": i["total"],
            "Currency": i["currency"],
        }
        for i in invoices
    ]


def xlsx(sheets: dict[str, list[dict]]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as xw:
        for name, rows in sheets.items():
            pd.DataFrame(rows).to_excel(xw, sheet_name=name, index=False)
    return buf.getvalue()


def csv(rows: list[dict], sep=",") -> bytes:
    return pd.DataFrame(rows).to_csv(index=False, sep=sep).encode()
