import hashlib
import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from . import jobs
from .config import settings
from .db import get_session, init_db
from .models import Correction, Document, Invoice
from .pipeline.loaders import EXTENSIONS, CorruptFile, UnsupportedFile, detect_type
from .pipeline.normalize import parse_date
from .pipeline.validate import cross_check, validate
from .schemas import (
    DocumentDetail,
    DocumentRow,
    DocumentStatus,
    InvoiceCorrection,
    InvoiceDetail,
    InvoiceRow,
    Page,
)
from .search import filter_invoices, semantic_search

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def require_key(x_api_key: str | None = Header(default=None)):
    if settings.api_key and x_api_key != settings.api_key:
        raise HTTPException(401, "Missing or wrong API key")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    yield


app = FastAPI(
    title="Invoice Document Intelligence",
    version="1.0.0",
    dependencies=[Depends(require_key)],
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "queue": jobs.backend_name(),
        "llm": settings.llm_provider,
        "reset": settings.allow_reset,
    }


@app.post("/api/reset")
def reset(session: Session = Depends(get_session)):
    """Delete every document and its results. Only when ALLOW_RESET=true (demos)."""
    if not settings.allow_reset:
        raise HTTPException(403, "Reset is turned off")
    docs = session.scalars(select(Document)).all()
    for doc in docs:
        Path(doc.stored_path).unlink(missing_ok=True)
        session.delete(doc)
    session.commit()
    return {"deleted": len(docs)}


# ------------------------------------------------------------------ documents

def _row(doc: Document) -> DocumentRow:
    row = DocumentRow.model_validate(doc)
    row.invoice_count = len(doc.invoices)
    row.review_count = sum(1 for i in doc.invoices if i.needs_review)
    return row


@app.post("/api/documents", status_code=201, response_model=list[DocumentRow])
async def upload(files: list[UploadFile] = File(...), session: Session = Depends(get_session)):
    if len(files) > settings.max_files_per_request:
        raise HTTPException(400, f"Upload at most {settings.max_files_per_request} files at a time")

    limit = settings.max_upload_mb * 1024 * 1024
    created = []
    for upload_file in files:
        name = Path(upload_file.filename or "file").name[:200]
        ext = Path(name).suffix.lower()
        if ext not in EXTENSIONS:
            raise HTTPException(400, f"{name}: unsupported file type. Allowed: {', '.join(sorted(EXTENSIONS))}")

        # Stream to disk under a random name; the original name is only kept in the database.
        stored = settings.upload_dir / f"{uuid.uuid4().hex}{ext}"
        digest, size, head = hashlib.sha256(), 0, b""
        with stored.open("wb") as out:
            while chunk := await upload_file.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    out.close()
                    stored.unlink(missing_ok=True)
                    raise HTTPException(413, f"{name} is larger than {settings.max_upload_mb} MB")
                if not head:
                    head = chunk[:4096]
                digest.update(chunk)
                out.write(chunk)

        doc = Document(filename=name, stored_path=str(stored), sha256=digest.hexdigest(), size_bytes=size, file_type="")
        try:
            if size == 0:
                raise CorruptFile("The file is empty")
            doc.file_type = detect_type(name, head)
        except (CorruptFile, UnsupportedFile) as exc:
            # Keep the record so the user sees why it failed and can replace the file.
            doc.file_type = EXTENSIONS.get(ext, "unknown")
            doc.status, doc.error = "failed", str(exc)
        session.add(doc)
        session.commit()
        created.append(doc)

    for doc in created:
        if doc.status == "queued":
            jobs.enqueue(doc.id)
    return [_row(d) for d in created]


@app.get("/api/documents", response_model=Page)
def list_documents(
    status: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    session: Session = Depends(get_session),
):
    stmt = select(Document)
    if status:
        stmt = stmt.where(Document.status == status)
    total = session.scalar(select(func.count()).select_from(stmt.subquery()))
    docs = session.scalars(
        stmt.options(selectinload(Document.invoices)).order_by(Document.id.desc()).limit(limit).offset(offset)
    ).all()
    return Page(total=total, items=[_row(d) for d in docs])


@app.get("/api/documents/{doc_id}", response_model=DocumentDetail)
def get_document(doc_id: int, session: Session = Depends(get_session)):
    doc = _get_doc(session, doc_id)
    detail = DocumentDetail.model_validate(doc)
    detail.invoice_count = len(doc.invoices)
    detail.review_count = sum(1 for i in doc.invoices if i.needs_review)
    return detail


@app.get("/api/documents/{doc_id}/status", response_model=DocumentStatus)
def document_status(doc_id: int, session: Session = Depends(get_session)):
    return _get_doc(session, doc_id)


@app.get("/api/documents/{doc_id}/file")
def document_file(doc_id: int, session: Session = Depends(get_session)):
    doc = _get_doc(session, doc_id)
    path = Path(doc.stored_path)
    if not path.exists():
        raise HTTPException(404, "File is no longer stored")
    return FileResponse(path, filename=doc.filename)


@app.post("/api/documents/{doc_id}/reprocess", response_model=DocumentStatus)
def reprocess(doc_id: int, session: Session = Depends(get_session)):
    doc = _get_doc(session, doc_id)
    if doc.status in ("queued", "processing"):
        raise HTTPException(409, "The document is already being processed")
    try:
        doc.file_type = detect_type(doc.filename, Path(doc.stored_path).read_bytes()[:4096])
    except (CorruptFile, UnsupportedFile, OSError) as exc:
        raise HTTPException(422, f"Cannot reprocess: {exc}")
    doc.status, doc.error = "queued", None
    session.commit()
    jobs.enqueue(doc.id)
    return doc


@app.post("/api/documents/reprocess-failed")
def reprocess_failed(session: Session = Depends(get_session)):
    queued = []
    for doc in session.scalars(select(Document).where(Document.status == "failed")).all():
        try:
            doc.file_type = detect_type(doc.filename, Path(doc.stored_path).read_bytes()[:4096])
        except (CorruptFile, UnsupportedFile, OSError):
            continue  # the file itself is broken; retrying will not help
        doc.status, doc.error = "queued", None
        queued.append(doc.id)
    session.commit()
    for doc_id in queued:
        jobs.enqueue(doc_id)
    return {"queued": queued}


@app.delete("/api/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, session: Session = Depends(get_session)):
    doc = _get_doc(session, doc_id)
    Path(doc.stored_path).unlink(missing_ok=True)
    session.delete(doc)
    session.commit()


def _get_doc(session: Session, doc_id: int) -> Document:
    doc = session.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


# ------------------------------------------------------------------ invoices

@app.get("/api/invoices", response_model=Page)
def list_invoices(
    q: str | None = None,
    supplier: str | None = None,
    customer: str | None = None,
    currency: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    min_total: float | None = None,
    max_total: float | None = None,
    needs_review: bool | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    session: Session = Depends(get_session),
):
    total, rows = filter_invoices(
        session, q, supplier, customer, currency, date_from, date_to, min_total, max_total, needs_review, limit, offset
    )
    items = []
    for inv in rows:
        row = InvoiceRow.model_validate({**inv.__dict__, "filename": inv.document.filename})
        items.append(row)
    return Page(total=total, items=items)


@app.get("/api/invoices/{invoice_id}", response_model=InvoiceDetail)
def get_invoice(invoice_id: int, session: Session = Depends(get_session)):
    inv = _get_invoice(session, invoice_id)
    return InvoiceDetail.model_validate({**_invoice_dict(inv), "filename": inv.document.filename})


@app.patch("/api/invoices/{invoice_id}", response_model=InvoiceDetail)
def correct_invoice(invoice_id: int, body: InvoiceCorrection, session: Session = Depends(get_session)):
    inv = _get_invoice(session, invoice_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "Nothing to change")

    if "invoice_date" in changes and changes["invoice_date"]:
        iso = parse_date(changes["invoice_date"])
        if not iso:
            raise HTTPException(422, "invoice_date must be a valid date, e.g. 2026-03-31")
        changes["invoice_date"] = iso
    if changes.get("currency"):
        if not re.fullmatch(r"[A-Za-z]{3}", changes["currency"]):
            raise HTTPException(422, "currency must be a 3-letter code such as USD")
        changes["currency"] = changes["currency"].upper()

    confidence = dict(inv.confidence or {})
    ungrounded = [f for f in confidence.get("_ungrounded", []) if f not in changes]
    for field, value in changes.items():
        old = getattr(inv, field)
        if field == "line_items":
            value = [li if isinstance(li, dict) else li.model_dump() for li in value or []]
        if old == value:
            continue
        session.add(Correction(invoice=inv, field=field, old_value=_s(old), new_value=_s(value)))
        setattr(inv, field, value)
        confidence[field] = 1.0  # a person checked it
    confidence["_ungrounded"] = ungrounded
    if not ungrounded:
        confidence.pop("_ungrounded")
    inv.confidence = confidence
    inv.corrected = True

    validate(session, inv, inv.document)
    doc = inv.document
    if doc.status in ("done", "needs_review"):
        doc.status = "needs_review" if any(i.needs_review for i in doc.invoices) else "done"
    session.commit()
    return get_invoice(invoice_id, session)


def _get_invoice(session: Session, invoice_id: int) -> Invoice:
    inv = session.get(Invoice, invoice_id)
    if not inv:
        raise HTTPException(404, "Invoice not found")
    return inv


def _invoice_dict(inv: Invoice) -> dict:
    return {**{c: getattr(inv, c) for c in inv.__table__.columns.keys()}, "issues": inv.issues, "corrections": inv.corrections}


def _s(v) -> str | None:
    return None if v is None else str(v)


# ------------------------------------------------------------------ search and checks

@app.get("/api/search")
def search(q: str = Query(..., min_length=2), limit: int = Query(10, le=50), session: Session = Depends(get_session)):
    return {"query": q, "results": semantic_search(session, q, limit)}


@app.get("/api/cross-check")
def cross_verification(session: Session = Depends(get_session)):
    report = cross_check(session)
    return {
        "checked": len(report),
        "mismatches": sum(1 for r in report if r["status"] == "mismatch"),
        "items": report,
    }


@app.get("/api/stats")
def stats(session: Session = Depends(get_session)):
    by_status = dict(session.execute(select(Document.status, func.count()).group_by(Document.status)).all())
    return {
        "documents": sum(by_status.values()),
        "by_status": by_status,
        "invoices": session.scalar(select(func.count(Invoice.id))),
        "needs_review": session.scalar(select(func.count(Invoice.id)).where(Invoice.needs_review.is_(True))),
    }
