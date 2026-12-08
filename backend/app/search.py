"""Keyword filtering and semantic search over processed invoices."""

import numpy as np
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .models import Chunk, Document, Invoice
from .pipeline.embed import embed


def filter_invoices(
    session: Session,
    q: str | None = None,
    supplier: str | None = None,
    customer: str | None = None,
    currency: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    min_total: float | None = None,
    max_total: float | None = None,
    needs_review: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[Invoice]]:
    stmt = select(Invoice).join(Document)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                Invoice.invoice_number.ilike(like),
                Invoice.supplier_name.ilike(like),
                Invoice.customer_name.ilike(like),
                Document.filename.ilike(like),
                Document.text.ilike(like),
            )
        )
    if supplier:
        stmt = stmt.where(Invoice.supplier_name.ilike(f"%{supplier}%"))
    if customer:
        stmt = stmt.where(Invoice.customer_name.ilike(f"%{customer}%"))
    if currency:
        stmt = stmt.where(Invoice.currency == currency.upper())
    if date_from:
        stmt = stmt.where(Invoice.invoice_date >= date_from)
    if date_to:
        stmt = stmt.where(Invoice.invoice_date <= date_to)
    if min_total is not None:
        stmt = stmt.where(Invoice.total >= min_total)
    if max_total is not None:
        stmt = stmt.where(Invoice.total <= max_total)
    if needs_review is not None:
        stmt = stmt.where(Invoice.needs_review == needs_review)

    total = session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = session.scalars(
        stmt.options(selectinload(Invoice.document)).order_by(Invoice.id.desc()).limit(limit).offset(offset)
    ).all()
    return total, list(rows)


def semantic_search(session: Session, query: str, limit: int = 10) -> list[dict]:
    """Find documents by meaning, e.g. 'cleaning services in March' or 'laptop purchase'."""
    vector = embed([query])[0]

    if session.bind.dialect.name == "postgresql":
        distance = Chunk.embedding.cosine_distance(vector)
        rows = session.execute(
            select(Chunk, distance.label("distance")).order_by(distance).limit(limit * 3)
        ).all()
        scored = [(chunk, 1 - float(dist)) for chunk, dist in rows]
    else:
        # Without pgvector, score in memory. Fine for thousands of chunks; use Postgres beyond that.
        chunks = session.scalars(select(Chunk)).all()
        if not chunks:
            return []
        matrix = np.array([c.embedding for c in chunks], dtype=np.float32)
        q = np.array(vector, dtype=np.float32)
        scores = matrix @ q / (np.linalg.norm(matrix, axis=1) * np.linalg.norm(q) + 1e-9)
        order = np.argsort(-scores)[: limit * 3]
        scored = [(chunks[i], float(scores[i])) for i in order]

    results, seen = [], set()
    for chunk, score in scored:
        key = (chunk.document_id, chunk.invoice_id)
        if key in seen:
            continue
        seen.add(key)
        doc = session.get(Document, chunk.document_id)
        inv = session.get(Invoice, chunk.invoice_id) if chunk.invoice_id else None
        results.append(
            {
                "score": round(score, 4),
                "document_id": chunk.document_id,
                "filename": doc.filename if doc else None,
                "invoice_id": chunk.invoice_id,
                "invoice_number": inv.invoice_number if inv else None,
                "supplier_name": inv.supplier_name if inv else None,
                "total": inv.total if inv else None,
                "currency": inv.currency if inv else None,
                "snippet": chunk.text[:240],
            }
        )
        if len(results) >= limit:
            break
    return results
