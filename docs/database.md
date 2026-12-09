# Database schema

The tables are created from the SQLAlchemy models in `backend/app/models.py`.

```mermaid
erDiagram
    documents ||--o{ invoices : contains
    documents ||--o{ processing_events : "history"
    documents ||--o{ chunks : "search index"
    invoices ||--o{ validation_issues : has
    invoices ||--o{ corrections : "edited by people"
    invoices |o--o{ chunks : describes

    documents {
        int id PK
        string filename
        string stored_path
        string file_type "pdf, image, xlsx, xls, csv"
        string sha256 "finds identical uploads"
        int size_bytes
        string status "queued, processing, done, needs_review, failed"
        text error
        int attempts
        int page_count
        int pages_done "progress"
        int ocr_pages
        text text "full extracted text"
        int processing_ms
        datetime created_at
        datetime updated_at
    }
    invoices {
        int id PK
        int document_id FK
        string source_ref "page 2 or Sheet1 row 5"
        string method "llm, rules, table"
        string invoice_number
        string invoice_key "normalised number, for duplicates"
        string invoice_date "ISO date"
        string supplier_name
        string customer_name
        float subtotal
        float tax
        float total
        string currency "ISO code"
        json line_items
        json confidence "per field, plus ungrounded fields"
        bool needs_review
        bool corrected
    }
    validation_issues {
        int id PK
        int invoice_id FK
        string code "total_mismatch, duplicate_invoice, ..."
        string field
        string severity "error or warning"
        text message
    }
    corrections {
        int id PK
        int invoice_id FK
        string field
        text old_value
        text new_value
        datetime created_at
    }
    processing_events {
        int id PK
        int document_id FK
        string stage "started, text, extract, validate, index, finished, failed"
        text message
        int duration_ms
        datetime created_at
    }
    chunks {
        int id PK
        int document_id FK
        int invoice_id FK
        text text
        vector embedding "pgvector(384) on Postgres, JSON on SQLite"
    }
```

## Notes

- **One document, many invoices.** A batch PDF can hold several invoices and a ledger holds
  one per row, so invoices are their own table rather than columns on the document.
- **Line items as JSON.** They are always read and written together with their invoice and are
  never queried on their own, so a separate table would add joins without adding value.
- **Indexes** on the columns used for filtering: status, invoice number and key, date, supplier,
  total and the review flag.
- **History is append-only.** `processing_events` keeps every attempt, so a reprocessed
  document shows both the failure and the retry.
- **Money as float** with a 2-cent tolerance in every comparison. For a production ledger I
  would switch to `NUMERIC(14,2)`; it is a one-line change per column.
