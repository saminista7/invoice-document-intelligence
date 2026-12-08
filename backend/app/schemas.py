from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class IssueOut(Orm):
    code: str
    field: str | None
    severity: str
    message: str


class EventOut(Orm):
    stage: str
    message: str
    duration_ms: int | None
    created_at: datetime


class CorrectionOut(Orm):
    field: str
    old_value: str | None
    new_value: str | None
    created_at: datetime


class LineItem(BaseModel):
    description: str
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None


class InvoiceOut(Orm):
    id: int
    document_id: int
    source_ref: str
    method: str
    invoice_number: str | None
    invoice_date: str | None
    supplier_name: str | None
    customer_name: str | None
    subtotal: float | None
    tax: float | None
    total: float | None
    currency: str | None
    line_items: list[LineItem]
    confidence: dict
    needs_review: bool
    corrected: bool
    issues: list[IssueOut]
    corrections: list[CorrectionOut] = []


class InvoiceDetail(InvoiceOut):
    filename: str


class InvoiceRow(Orm):
    id: int
    document_id: int
    filename: str
    source_ref: str
    invoice_number: str | None
    invoice_date: str | None
    supplier_name: str | None
    customer_name: str | None
    total: float | None
    currency: str | None
    needs_review: bool


class DocumentRow(Orm):
    id: int
    filename: str
    file_type: str
    size_bytes: int
    status: str
    error: str | None
    attempts: int
    page_count: int
    pages_done: int
    ocr_pages: int
    processing_ms: int | None
    invoice_count: int = 0
    review_count: int = 0
    created_at: datetime
    updated_at: datetime


class DocumentDetail(DocumentRow):
    invoices: list[InvoiceOut]
    events: list[EventOut]
    text: str | None


class DocumentStatus(Orm):
    id: int
    status: str
    error: str | None
    page_count: int
    pages_done: int


class Page(BaseModel):
    total: int
    items: list


class InvoiceCorrection(BaseModel):
    """Only the fields that are sent are changed. Send null to clear a field."""

    model_config = ConfigDict(extra="forbid")

    invoice_number: str | None = Field(default=None, max_length=100)
    invoice_date: str | None = None
    supplier_name: str | None = Field(default=None, max_length=255)
    customer_name: str | None = Field(default=None, max_length=255)
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    currency: str | None = Field(default=None, max_length=3)
    line_items: list[LineItem] | None = None
