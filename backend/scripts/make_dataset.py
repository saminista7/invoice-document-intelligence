"""Build a labelled test set of invoices in every supported format.

Real customer invoices cannot be published, so this script generates them: two different
invoice layouts, several date and currency styles, and realistic damage for the scanned
copies (low resolution, noise, blur, slight rotation, JPEG artefacts). Some invoices carry
deliberate mistakes so the validation rules can be measured too.

Every file gets its expected answer in labels.json.

    python scripts/make_dataset.py --out ../dataset --count 40
"""

import argparse
import io
import json
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pymupdf
from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

SUPPLIERS = [
    "Northwind Office Supplies Ltd", "Bluefield Logistics", "Greenleaf Catering Co",
    "Apex IT Solutions", "Riverbank Printing House", "Summit Cleaning Services",
    "Harbor Electrical Works", "Brightline Software Ltd", "Oakwood Furniture Mart",
    "Delta Packaging Industries",
]
CUSTOMERS = [
    "Care Guide Ltd", "Sunrise Hospital", "Metro Builders", "Kingsway Pharma",
    "Lakeview School", "Crescent Textiles", "Pioneer Foods", "Unity Bank",
]
PRODUCTS = [
    ("A4 copy paper (box)", 18, 45), ("Laser printer toner", 40, 120), ("Office chair", 85, 260),
    ("Network switch 24-port", 150, 420), ("Monthly cleaning service", 300, 900),
    ("Lunch catering (per head)", 6, 15), ("Delivery charge", 20, 80), ("Software licence (annual)", 200, 1500),
    ("Electrical wiring repair", 60, 400), ("Cardboard boxes (pack of 50)", 25, 70),
    ("Business cards (500)", 30, 90), ("Desk lamp", 15, 55),
]
CURRENCIES = [("USD", "$"), ("EUR", "EUR "), ("BDT", "BDT "), ("GBP", "GBP ")]


def money(v: float) -> str:
    return f"{v:,.2f}"


def make_invoice(rng: random.Random, n: int) -> dict:
    items = []
    for desc, lo, hi in rng.sample(PRODUCTS, rng.randint(1, 5)):
        qty = rng.randint(1, 12)
        price = round(rng.uniform(lo, hi), 2)
        items.append({"description": desc, "quantity": qty, "unit_price": price, "amount": round(qty * price, 2)})
    subtotal = round(sum(i["amount"] for i in items), 2)
    rate = rng.choice([0.05, 0.075, 0.1, 0.15])
    tax = round(subtotal * rate, 2)
    code, symbol = rng.choice(CURRENCIES)
    return {
        "invoice_number": f"{rng.choice(['INV', 'NW', 'BL', 'AX'])}-{2026}-{1000 + n}",
        "invoice_date": (date(2026, 1, 5) + timedelta(days=rng.randint(0, 300))).isoformat(),
        "supplier_name": rng.choice(SUPPLIERS),
        "customer_name": rng.choice(CUSTOMERS),
        "subtotal": subtotal,
        "tax": tax,
        "tax_rate": rate,
        "total": round(subtotal + tax, 2),
        "currency": code,
        "symbol": symbol,
        "line_items": items,
        "layout": rng.choice(["a", "b"]),
    }


def draw_invoice(c: canvas.Canvas, inv: dict) -> None:
    w, h = A4
    y = h - 60
    d = date.fromisoformat(inv["invoice_date"])
    sym = inv["symbol"]
    if inv["layout"] == "a":
        c.setFont("Helvetica-Bold", 16)
        c.drawString(50, y, inv["supplier_name"])
        c.setFont("Helvetica", 9)
        c.drawString(50, y - 14, "12 Commerce Road, Dhaka 1212  |  accounts@example.com")
        c.setFont("Helvetica-Bold", 22)
        c.drawRightString(w - 50, y, "INVOICE")
        c.setFont("Helvetica", 10)
        c.drawRightString(w - 50, y - 22, f"Invoice No: {inv['invoice_number']}")
        c.drawRightString(w - 50, y - 36, f"Invoice Date: {d.strftime('%d %B %Y')}")
        c.drawRightString(w - 50, y - 50, f"Due Date: {(d + timedelta(days=30)).strftime('%d %B %Y')}")
        c.setFont("Helvetica-Bold", 10)
        c.drawString(50, y - 80, "Bill To:")
        c.setFont("Helvetica", 10)
        c.drawString(50, y - 94, inv["customer_name"])
        labels = ("Subtotal", f"Tax ({inv['tax_rate'] * 100:g}%)", "Total")
    elif inv["layout"] == "c":
        # Held-out layout: never used while writing the extraction rules.
        c.setFont("Helvetica-Bold", 14)
        c.drawCentredString(w / 2, y, "BILL")
        c.setFont("Helvetica", 10)
        c.drawString(50, y - 30, f"Seller - {inv['supplier_name']}")
        c.drawString(50, y - 44, f"Buyer - {inv['customer_name']}")
        c.drawRightString(w - 50, y - 30, f"Bill No. {inv['invoice_number']}")
        c.drawRightString(w - 50, y - 44, f"Dated {d.strftime('%B %d, %Y')}")
        labels = ("Total before VAT", "VAT amount", "Total payable")
        sym = ""
    else:
        c.setFont("Helvetica-Bold", 20)
        c.drawString(50, y, "TAX INVOICE")
        c.setFont("Helvetica", 10)
        c.drawString(50, y - 24, f"Supplier: {inv['supplier_name']}")
        c.drawString(50, y - 38, f"Invoice #: {inv['invoice_number']}")
        c.drawString(50, y - 52, f"Date of issue: {d.strftime('%d/%m/%Y')}")
        c.drawString(50, y - 66, f"Customer: {inv['customer_name']}")
        c.drawString(50, y - 80, f"Currency: {inv['currency']}")
        labels = ("Net amount", f"VAT {inv['tax_rate'] * 100:g}%", "Amount Due")

    ty = y - 130
    c.setFont("Helvetica-Bold", 10)
    for x, text in ((50, "Description"), (320, "Qty"), (390, "Unit Price"), (480, "Amount")):
        c.drawString(x, ty, text)
    c.line(50, ty - 4, w - 50, ty - 4)
    c.setFont("Helvetica", 10)
    for item in inv["line_items"]:
        ty -= 18
        c.drawString(50, ty, item["description"])
        c.drawString(320, ty, str(item["quantity"]))
        c.drawString(390, ty, money(item["unit_price"]))
        c.drawString(480, ty, money(item["amount"]))
    c.line(50, ty - 8, w - 50, ty - 8)
    for i, (label, value) in enumerate(zip(labels, (inv["subtotal"], inv["tax"], inv["total"]))):
        if value is None:
            continue
        c.setFont("Helvetica-Bold" if i == 2 else "Helvetica", 10)
        c.drawString(360, ty - 28 - 16 * i, label)
        suffix = f" {inv['currency']}" if inv["layout"] == "c" else ""
        c.drawString(480, ty - 28 - 16 * i, f"{sym}{money(value)}{suffix}")
    c.setFont("Helvetica", 8)
    c.drawString(50, 60, "Payment within 30 days. Thank you for your business.")
    c.showPage()


def pdf_bytes(invoices: list[dict]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for inv in invoices:
        draw_invoice(c, inv)
    c.save()
    return buf.getvalue()


def scan(pdf: bytes, rng: random.Random, dpi: int, noise: float, angle: float) -> list[Image.Image]:
    """Render PDF pages to images and damage them like a cheap scanner would."""
    pages = []
    for page in pymupdf.open(stream=pdf, filetype="pdf"):
        img = Image.open(io.BytesIO(page.get_pixmap(dpi=dpi).tobytes("png"))).convert("L")
        img = img.rotate(angle, expand=True, fillcolor=255, resample=Image.BICUBIC)
        arr = np.array(img).astype(np.float32)
        arr += np.random.default_rng(rng.randint(0, 10**6)).normal(0, noise, arr.shape)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
        pages.append(img)
    return pages


def images_to_pdf(images: list[Image.Image]) -> bytes:
    doc = pymupdf.open()
    for img in images:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=60)
        page = doc.new_page(width=img.width * 72 / 150, height=img.height * 72 / 150)
        page.insert_image(page.rect, stream=buf.getvalue())
    return doc.tobytes()


def label(inv: dict) -> dict:
    keep = ("invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency")
    return {**{k: inv[k] for k in keep}, "line_items": inv["line_items"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="../dataset")
    ap.add_argument("--count", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    out = Path(args.out)
    files_dir = out / "files"
    files_dir.mkdir(parents=True, exist_ok=True)
    labels: dict[str, dict] = {}
    invoices = [make_invoice(rng, n) for n in range(args.count)]

    # Deliberate problems, so validation can be measured.
    invoices[3]["total"] = round(invoices[3]["total"] + 50, 2)  # total does not add up
    invoices[8]["tax"] = None                                    # tax missing
    invoices[8]["total"] = invoices[8]["subtotal"]
    invoices[13]["line_items"][0]["amount"] = round(invoices[13]["line_items"][0]["amount"] + 10, 2)
    expected_flags = {0: ["duplicate_invoice"], 3: ["total_mismatch"], 8: ["missing_field"], 13: ["line_items_mismatch"]}

    formats = ["pdf", "scan_pdf", "png", "jpg", "tiff"]
    for n, inv in enumerate(invoices):
        fmt = formats[n % len(formats)]
        name = f"invoice_{n:02d}_{fmt}"
        pdf = pdf_bytes([inv])
        low_quality = n % 7 == 0
        dpi, noise, angle = (110, 18.0, rng.uniform(-2.5, 2.5)) if low_quality else (150, 8.0, rng.uniform(-1, 1))
        if fmt == "pdf":
            path = files_dir / f"{name}.pdf"
            path.write_bytes(pdf)
        elif fmt == "scan_pdf":
            path = files_dir / f"{name}.pdf"
            path.write_bytes(images_to_pdf(scan(pdf, rng, dpi, noise, angle)))
        else:
            img = scan(pdf, rng, dpi, noise, angle)[0]
            ext = {"png": "png", "jpg": "jpg", "tiff": "tif"}[fmt]
            path = files_dir / f"{name}.{ext}"
            if fmt == "jpg":
                img.save(path, quality=55)
            else:
                img.save(path)
        labels[path.name] = {
            "kind": fmt,
            "low_quality": low_quality,
            "invoices": [label(inv)],
            "expected_flags": expected_flags.get(n, []),
        }

    # A multi-invoice batch scan: three invoices in one PDF.
    batch = [make_invoice(rng, 100 + k) for k in range(3)]
    (files_dir / "batch_3_invoices.pdf").write_bytes(images_to_pdf(scan(pdf_bytes(batch), rng, 150, 8.0, 0.5)))
    labels["batch_3_invoices.pdf"] = {"kind": "scan_pdf", "low_quality": False, "invoices": [label(i) for i in batch], "expected_flags": []}

    # The same invoice uploaded twice under another name: should be flagged as a duplicate.
    (files_dir / "invoice_00_copy.pdf").write_bytes(pdf_bytes([invoices[0]]))
    labels["invoice_00_copy.pdf"] = {"kind": "pdf", "low_quality": False, "invoices": [label(invoices[0])], "expected_flags": ["duplicate_invoice"]}

    # Held-out layout "c", in three formats. Reported separately as the honest estimate for
    # documents the rules were not written against.
    for k in range(9):
        inv = make_invoice(rng, 200 + k)
        inv["layout"] = "c"
        fmt = ["pdf", "scan_pdf", "png"][k % 3]
        pdf = pdf_bytes([inv])
        name = f"holdout_{k:02d}_{fmt}"
        if fmt == "pdf":
            path = files_dir / f"{name}.pdf"
            path.write_bytes(pdf)
        elif fmt == "scan_pdf":
            path = files_dir / f"{name}.pdf"
            path.write_bytes(images_to_pdf(scan(pdf, rng, 150, 8.0, rng.uniform(-1, 1))))
        else:
            path = files_dir / f"{name}.png"
            scan(pdf, rng, 150, 8.0, rng.uniform(-1, 1))[0].save(path)
        labels[path.name] = {"kind": fmt, "holdout": True, "low_quality": False, "invoices": [label(inv)], "expected_flags": []}

    # Accounting ledgers: an Excel workbook with two sheets and a CSV export.
    def ledger_rows(items):
        return [
            {
                "Invoice No": i["invoice_number"], "Invoice Date": i["invoice_date"], "Supplier": i["supplier_name"],
                "Customer": i["customer_name"], "Subtotal": i["subtotal"], "VAT": i["tax"], "Total": i["total"],
                "Currency": i["currency"],
            }
            for i in items
        ]
    ledger = ledger_rows(invoices[:20])
    ledger[5]["Total"] = round(ledger[5]["Total"] + 100, 2)  # disagrees with the PDF: cross-check must catch it
    with pd.ExcelWriter(files_dir / "ledger_q1.xlsx") as xw:
        pd.DataFrame(ledger[:12]).to_excel(xw, sheet_name="January-March", index=False)
        pd.DataFrame(ledger[12:]).to_excel(xw, sheet_name="April-June", index=False)
        pd.DataFrame({"Note": ["Exported from the accounting system"]}).to_excel(xw, sheet_name="Notes", index=False)
    labels["ledger_q1.xlsx"] = {
        "kind": "xlsx", "low_quality": False,
        "invoices": [{**label(i), "line_items": []} for i in invoices[:20]],
        "ledger_overrides": {invoices[5]["invoice_number"]: {"total": ledger[5]["Total"]}},
        "expected_flags": [],
    }
    csv_rows = ledger_rows(invoices[20:])
    pd.DataFrame(csv_rows).to_csv(files_dir / "ledger_q2.csv", index=False)
    labels["ledger_q2.csv"] = {
        "kind": "csv", "low_quality": False,
        "invoices": [{**label(i), "line_items": []} for i in invoices[20:]],
        "expected_flags": [],
    }

    # Broken files that must fail cleanly.
    (files_dir / "corrupted.pdf").write_bytes(b"%PDF-1.4\n" + bytes(rng.getrandbits(8) for _ in range(800)))
    (files_dir / "not_really_an_image.png").write_bytes(b"this is plain text pretending to be a PNG")
    labels["corrupted.pdf"] = {"kind": "corrupt", "expect_failure": True, "invoices": [], "expected_flags": []}
    labels["not_really_an_image.png"] = {"kind": "corrupt", "expect_failure": True, "invoices": [], "expected_flags": []}

    (out / "labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    print(f"Wrote {len(labels)} files to {files_dir}")


if __name__ == "__main__":
    main()
