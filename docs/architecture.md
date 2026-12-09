# Architecture

## The big picture

```mermaid
flowchart LR
    UI[Next.js web app] -->|upload, review, search| API[FastAPI]
    API -->|save file| FS[(File storage)]
    API -->|metadata, results| DB[(PostgreSQL + pgvector)]
    API -->|enqueue job| Q[(Redis queue)]
    Q --> W1[Worker]
    Q --> W2[Worker]
    W1 & W2 --> P

    subgraph P[Processing job, one per document]
        direction TB
        L[1. Load<br/>PDF text layer, OCR for scans and images,<br/>pandas for Excel and CSV] --> S[2. Split<br/>batch PDFs into single invoices]
        S --> E[3. Extract<br/>LLM or rules, then grounding check]
        E --> V[4. Validate<br/>totals, line items, duplicates, missing fields]
        V --> I[5. Index<br/>embeddings for semantic search]
    end

    P -->|results, issues, history| DB
```

The API never does heavy work itself. An upload is saved to disk, recorded in the database
with status `queued`, and handed to the queue. Workers pick jobs up, so OCR on a 1000-page
PDF does not slow down anyone else using the app, and throughput grows by adding workers.

Without Redis, the same job function runs in a thread pool inside the API process. That keeps
local setup to "install and run", and the code path is identical.

## Processing steps

**1. Load.** The file type is decided by the extension and then confirmed by the first bytes
of the file, so a renamed text file is rejected instead of crashing a parser later. PDFs are
read page by page: a page with a real text layer is used directly (fast, exact), and a page
without one is rendered at 200 DPI and sent to OCR. Images go straight to OCR, including
multi-page TIFFs. Excel files are read sheet by sheet, CSV files with automatic separator
detection. Broken files end as `failed` with a plain reason, never as a crash.

**OCR.** RapidOCR (PaddleOCR models running on ONNX). It installs with pip, needs no system
packages, and handles poor scans well. Before OCR the image is converted to grayscale,
scaled up if small, contrast-corrected (CLAHE) and de-noised. After OCR the text boxes are put
back into reading order. Tilted pages are handled by measuring the angle of the text boxes
and rotating the coordinates back before grouping lines, so columns do not get mixed up.

**2. Split.** A batch scan often holds many invoices. A new invoice starts on a page that
shows a different invoice number; pages without a number (terms, continuation pages) stay
with the invoice before them.

**3. Extract.** Two extractors produce the same JSON shape:

- *LLM* (Gemini or OpenAI, chosen by config). Good with layouts it has never seen.
- *Rules*: label patterns such as "Invoice No", "Bill To", "Total". Free, fast and predictable,
  and used as the fallback when the LLM is off, fails or is rate limited. When the LLM leaves a
  field empty and the rules found it, the rules' value is used with a lower confidence.

Then the **grounding check**: every extracted value must be found in the document text.
Names and invoice numbers are matched ignoring spaces and case (OCR often drops spaces),
amounts are matched as numbers, dates as dates. A value that is not in the text is removed and
the field is marked for review. This is the main defence against invented values: a model
can be confidently wrong, but it cannot get a number past this check that the document does
not contain.

**4. Validate.** Rules that a finance team would apply:

| Rule | Severity |
|---|---|
| Invoice number or total missing | error |
| Date, supplier, customer, subtotal, tax or currency missing | warning |
| Subtotal + tax ≠ total (2 cent tolerance for rounding) | error |
| Line items do not add up to the subtotal | error |
| Quantity × unit price ≠ line amount | warning |
| Negative or zero total, tax larger than subtotal, date in the future | error / warning |
| Same invoice number and supplier in another document | error, flagged on both copies |
| Exact same file uploaded twice | warning |
| Value removed by the grounding check, or confidence below 60% | warning |

An invoice with an error, a missing field or an ungrounded value is marked `needs_review`.

**Cross verification** compares every invoice number that appears in more than one document:
PDF against PDF, and PDF against Excel/CSV ledgers. Totals, subtotal, tax, date, supplier and
currency are compared and every difference is listed with the documents involved. A ledger row
that matches a PDF is the normal case, so it is not treated as a duplicate.

**5. Index.** Each invoice gets one search chunk (its key fields plus the start of its text);
documents with no invoices are chunked by length. Embeddings come from bge-small (384
dimensions) through fastembed, running locally on CPU. On Postgres they are stored in a
pgvector column and searched with cosine distance; on SQLite they are scored in memory.

## Manual corrections

`PATCH /api/invoices/{id}` changes only the fields that are sent. Each change is written to the
`corrections` table with the old and new value, the field's confidence becomes 100%, and the
invoice is validated again straight away, so fixing a wrong total clears the error.

## Design decisions

| Decision | Why |
|---|---|
| Python + FastAPI for the backend | The OCR, PDF and spreadsheet tools are Python libraries; one language for API and workers keeps the job code shared. |
| PostgreSQL + pgvector | One database for metadata, results, history and vectors. No separate vector database to run and keep in sync. |
| Redis + RQ | Simple, reliable job queue for Python. Workers scale horizontally. |
| SQLite and thread-pool fallback | Reviewers can run the whole thing with `pip install` and no Docker. |
| RapidOCR instead of Tesseract | Installs with pip, so there is no system package to set up on Windows, Mac or Linux. Its accuracy on the noisy scans is in the evaluation report. |
| LLM optional, rules always available | The system keeps working without an API key, offline, or when the provider is down or rate limited. |
| Grounding check after extraction | The task says "without inventing values". Checking against the source text enforces that for any extractor. |
| Local embedding model | No per-document API cost and no document text sent out just for search. |

## Security

- Optional API key on every request (`X-API-Key`), CORS limited to the frontend origin.
- Upload limits: size per file, number of files per request, allowed types only, and file
  content checked against the extension.
- Files are stored under random names; the original name is only kept in the database.
- All database access goes through SQLAlchemy with bound parameters.
- Secrets come from environment variables; nothing is committed.
- The Docker image runs as a non-root user.

What I would add for production: user accounts and roles instead of one shared key, virus
scanning of uploads, encryption at rest for the file store, and per-user rate limits.

## Scaling to the stated volume

Thousands of documents a day and PDFs around 1000 pages:

- Workers are stateless, so more workers means more throughput. Measured on a laptop CPU: a
  digital PDF page takes about 0.03 s, an OCR page about 1.5 to 2 s (see the evaluation report).
- For very large PDFs the next step is page-level jobs: split the PDF into page ranges, OCR them
  in parallel, then merge. The job already reports page-by-page progress, so the UI would not change.
- OCR can move to GPU (onnxruntime-gpu) for roughly a 5 to 10 times speed-up.
- LLM calls are rate limited in one place (`LLM_REQUESTS_PER_MINUTE`) and fall back to rules,
  so a slow provider never stops the pipeline.
