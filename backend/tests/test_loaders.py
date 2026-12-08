import pytest

from app.pipeline.loaders import CorruptFile, UnsupportedFile, detect_type, load
from samples import csv, digital_pdf, invoice, ledger_rows, png, scanned_pdf, tiff_two_pages, xlsx


def write(tmp_dir, name, data: bytes):
    path = tmp_dir / name
    path.write_bytes(data)
    return path


def test_detect_type_checks_content_not_just_extension():
    assert detect_type("a.pdf", b"%PDF-1.7") == "pdf"
    assert detect_type("a.PNG", b"\x89PNG\r\n") == "image"
    assert detect_type("a.xlsx", b"PK\x03\x04") == "xlsx"
    with pytest.raises(CorruptFile):
        detect_type("fake.pdf", b"hello world")
    with pytest.raises(UnsupportedFile):
        detect_type("notes.docx", b"PK\x03\x04")


def test_digital_pdf_uses_text_layer_without_ocr(tmp_dir):
    inv = invoice(1)
    loaded = load(write(tmp_dir, "a.pdf", digital_pdf(inv)), "pdf")
    assert len(loaded.pages) == 1
    assert not loaded.pages[0].ocr
    assert inv["invoice_number"] in loaded.text


def test_scanned_pdf_goes_through_ocr(tmp_dir):
    inv = invoice(2)
    loaded = load(write(tmp_dir, "scan.pdf", scanned_pdf(inv)), "pdf")
    assert loaded.pages[0].ocr
    assert inv["invoice_number"] in loaded.text.replace(" ", "")


def test_image_ocr_with_tilt(tmp_dir):
    inv = invoice(3)
    loaded = load(write(tmp_dir, "photo.png", png(inv, angle=2.0)), "image")
    assert inv["invoice_number"] in loaded.text.replace(" ", "")


def test_multipage_tiff(tmp_dir):
    a, b = invoice(4), invoice(5)
    loaded = load(write(tmp_dir, "batch.tif", tiff_two_pages(a, b)), "image")
    assert len(loaded.pages) == 2


def test_excel_reads_every_sheet(tmp_dir):
    data = xlsx({"Q1": ledger_rows([invoice(6)]), "Q2": ledger_rows([invoice(7), invoice(8)])})
    loaded = load(write(tmp_dir, "ledger.xlsx", data), "xlsx")
    assert [name for name, _ in loaded.tables] == ["Q1", "Q2"]
    assert len(loaded.tables[1][1]) == 2


def test_csv_with_semicolons(tmp_dir):
    loaded = load(write(tmp_dir, "ledger.csv", csv(ledger_rows([invoice(9)]), sep=";")), "csv")
    assert "Invoice No" in loaded.tables[0][1].columns


@pytest.mark.parametrize(
    "name, kind, data",
    [
        ("broken.pdf", "pdf", b"%PDF-1.4\n" + b"\x00garbage" * 50),
        ("broken.png", "image", b"\x89PNG\r\n\x1a\n" + b"junk" * 20),
        ("broken.xlsx", "xlsx", b"PK\x03\x04" + b"junk" * 20),
        ("empty.csv", "csv", b""),
    ],
)
def test_corrupted_files_raise_a_clear_error(tmp_dir, name, kind, data):
    with pytest.raises(CorruptFile):
        load(write(tmp_dir, name, data), kind)
