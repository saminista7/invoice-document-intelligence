"""The background job: one uploaded document from raw file to validated invoices."""

import logging
import time
from pathlib import Path

from ..db import SessionLocal
from ..models import Chunk, Document, Invoice, ProcessingEvent
from .embed import chunk_text, embed
from .extract import extract, extract_table
from .loaders import CorruptFile, UnsupportedFile, load
from .segment import page_label, split_invoices
from .validate import validate

log = logging.getLogger(__name__)

# Cap on chunks embedded per document, so one 1000-page PDF cannot stall the queue.
MAX_CHUNKS = 400


def process_document(document_id: int, session_factory=SessionLocal) -> None:
    session = session_factory()
    doc = session.get(Document, document_id)
    if doc is None:
        session.close()
        return

    started = time.perf_counter()
    doc.status = "processing"
    doc.error = None
    doc.attempts += 1
    doc.pages_done = 0
    session.commit()

    def event(stage: str, message: str = "", since: float | None = None):
        ms = int((time.perf_counter() - since) * 1000) if since else None
        session.add(ProcessingEvent(document_id=doc.id, stage=stage, message=message, duration_ms=ms))
        session.commit()

    def progress(done: int, total: int):
        doc.pages_done, doc.page_count = done, total
        session.commit()

    event("started", f"Attempt {doc.attempts}")
    try:
        t = time.perf_counter()
        loaded = load(Path(doc.stored_path), doc.file_type, progress)
        doc.text = loaded.text
        doc.ocr_pages = sum(1 for p in loaded.pages if p.ocr)
        if loaded.pages:
            doc.page_count = len(loaded.pages)
            low = [p.number for p in loaded.pages if p.ocr and (p.ocr_confidence or 0) < 0.7]
            note = f"; low OCR confidence on page(s) {low}" if low else ""
            event("text", f"{doc.page_count} page(s), {doc.ocr_pages} read with OCR{note}", t)
        else:
            event("text", f"{len(loaded.tables)} sheet(s) parsed", t)

        # Reprocessing starts from a clean slate.
        doc.invoices.clear()
        session.query(Chunk).filter(Chunk.document_id == doc.id).delete()
        session.flush()

        t = time.perf_counter()
        found = []
        if loaded.pages:
            if not doc.text.strip():
                raise CorruptFile("No readable text was found, even with OCR")
            for numbers, text in split_invoices(loaded.pages):
                result, method = extract(text)
                found.append((page_label(numbers), method, result, text))
        else:
            for sheet, df in loaded.tables:
                rows = extract_table(df)
                if not rows:
                    event("extract", f"Sheet '{sheet}' has no invoice columns; kept for search only")
                for row_no, result in rows:
                    found.append((f"{sheet} row {row_no}", "table", result, ""))
        event("extract", f"{len(found)} invoice(s) found", t)

        t = time.perf_counter()
        for ref, method, result, _ in found:
            inv = Invoice(
                document=doc,
                source_ref=ref,
                method=method,
                line_items=result["line_items"],
                confidence=result["confidence"],
                **{k: result[k] for k in (
                    "invoice_number", "invoice_date", "supplier_name", "customer_name",
                    "subtotal", "tax", "total", "currency",
                )},
            )
            session.add(inv)
            session.flush()
            validate(session, inv, doc)
        flagged = sum(1 for i in doc.invoices if i.needs_review)
        event("validate", f"{flagged} of {len(found)} invoice(s) need review", t)

        t = time.perf_counter()
        _index(session, doc, found)
        event("index", "Search index updated", t)

        doc.status = "needs_review" if flagged or not found else "done"
        doc.processing_ms = int((time.perf_counter() - started) * 1000)
        session.commit()
        event("finished", doc.status)
    except (CorruptFile, UnsupportedFile) as exc:
        session.rollback()
        _fail(session, doc, str(exc), started)
    except Exception as exc:  # anything unexpected still ends as a visible, retryable failure
        log.exception("Processing failed for document %s", document_id)
        session.rollback()
        _fail(session, doc, f"Unexpected error: {exc}", started)
    finally:
        session.close()


def _fail(session, doc: Document, message: str, started: float) -> None:
    doc.status = "failed"
    doc.error = message
    doc.processing_ms = int((time.perf_counter() - started) * 1000)
    session.add(ProcessingEvent(document_id=doc.id, stage="failed", message=message))
    session.commit()


def _index(session, doc: Document, found) -> None:
    pieces: list[tuple[int | None, str]] = []
    invoices = list(doc.invoices)
    for inv, (_, _, _, text) in zip(invoices, found):
        summary = " | ".join(
            str(v) for v in (inv.supplier_name, inv.customer_name, inv.invoice_number, inv.invoice_date, inv.total, inv.currency) if v
        )
        body = text[:1500] if text else ""
        pieces.append((inv.id, f"{summary}\n{body}".strip()))
    if not invoices:
        pieces = [(None, c) for c in chunk_text(doc.text or "")]
    pieces = [p for p in pieces if p[1]][:MAX_CHUNKS]
    vectors = embed([p[1] for p in pieces])
    for (invoice_id, text), vec in zip(pieces, vectors):
        session.add(Chunk(document_id=doc.id, invoice_id=invoice_id, text=text, embedding=vec))
