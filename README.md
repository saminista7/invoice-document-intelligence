# Invoice Document Intelligence

Upload invoices as PDFs, scans, photos, Excel sheets or CSV files. The system reads them,
pulls out the invoice data, checks the numbers, and flags anything a person should look at.
Everything it finds is searchable, by keyword or by meaning.

Built for the Care Guide AI Engineer assignment. Walkthrough video:
[Ahnaf_Samin_Care_Guide_Walkthrough.mp4](https://github.com/saminista7/invoice-document-intelligence/releases/download/v1.0/Ahnaf_Samin_Care_Guide_Walkthrough.mp4).

![Document review screen](docs/screenshots/review.png)

## Built with

Python, FastAPI, Redis + RQ workers, PostgreSQL with pgvector, Tesseract OCR, Gemini or OpenAI for extraction, Next.js and TypeScript for the review UI, Docker Compose.

## What it does

| Task | How |
|---|---|
| 1. Document processing | PDF (text layer, or OCR per page when scanned), JPG, PNG, TIFF (multi-page), XLSX and XLS (every sheet), CSV (any separator). Multi-invoice batch PDFs are split. Poor scans are cleaned and straightened before OCR. Corrupted or fake files fail with a clear reason. |
| 2. Information extraction | Invoice number, date, supplier, customer, subtotal, tax, total, currency and line items, as JSON. LLM (Gemini or OpenAI) or rule-based. Every value is checked against the document text, so nothing is invented. Missing means `null`, never a guess. |
| 3. Validation | Missing fields, bad numbers, subtotal + tax vs total, line items vs subtotal, quantity × price, duplicates across documents, re-uploaded files. Problem invoices are marked for review. Cross verification compares PDF against PDF and PDF against Excel/CSV ledgers. |
| 4. Backend API | FastAPI. Upload, status, results, search, corrections and reprocessing. OCR and extraction run in background workers (Redis + RQ). |
| 5. Database and search | PostgreSQL with pgvector: metadata, text, results, issues, history and embeddings. Keyword filters plus semantic search with a local embedding model. |
| 6. Frontend | Next.js. Multi-file upload, live progress, review and correct values, search, cross-check. |
| 7. Testing and evaluation | 64 automated tests. An evaluation script measures accuracy, speed, success and failure rates on a labelled dataset. |

## Results

Measured on a labelled set of 53 documents (93 invoices). Full reports:
[rules only](docs/evaluation.md) and [with Gemini](docs/evaluation_llm.md).

| | Rules only | With LLM (Gemini) |
|---|---|---|
| Field accuracy, layouts the rules were written for | 100% | 100% |
| Field accuracy, held-out layout never seen while building | 62.5% | 91.7% |
| Documents processed successfully | 100% (53/53) | 100% (53/53) |
| Corrupted files rejected cleanly | 2/2 | 2/2 |
| Planted errors caught by validation | 100% | 100% |
| Time per document, median | 1.7 s | 8.4 s |


## Run it

### Quick start, no Docker

Needs Python 3.11 and Node 20+.

```bash
# backend
cd backend
python -m venv .venv
.venv/Scripts/activate        # on Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000

# frontend, in a second terminal
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. This uses SQLite and runs jobs in a thread pool inside the API.
The first document takes longer because the OCR and search models are downloaded once (about
150 MB).

### Full setup with Docker

PostgreSQL with pgvector, Redis, the API, two workers and the web app:

```bash
docker compose up --build
```

### Using an LLM

Copy `backend/.env.example` to `backend/.env` and set:

```
LLM_PROVIDER=gemini          # or openai
GEMINI_API_KEY=your-key
LLM_REQUESTS_PER_MINUTE=8    # only needed on free tiers
```

Without a key everything still works with the rule-based extractor.

## API

Interactive docs at http://localhost:8000/docs.

| Method | Path | What it does |
|---|---|---|
| POST | `/api/documents` | Upload one or more files (`files` field, multipart) |
| GET | `/api/documents` | List documents, filter by `status` |
| GET | `/api/documents/{id}` | Document with its invoices, issues, history and text |
| GET | `/api/documents/{id}/status` | Status and page progress, for polling |
| GET | `/api/documents/{id}/file` | Download the original file |
| POST | `/api/documents/{id}/reprocess` | Run a document again |
| POST | `/api/documents/reprocess-failed` | Retry every failed document |
| DELETE | `/api/documents/{id}` | Delete a document and its results |
| GET | `/api/invoices` | Keyword search and filters: `q`, `supplier`, `customer`, `currency`, `date_from`, `date_to`, `min_total`, `max_total`, `needs_review` |
| GET | `/api/invoices/{id}` | One invoice with issues and correction history |
| PATCH | `/api/invoices/{id}` | Correct fields; the invoice is validated again |
| GET | `/api/search?q=` | Semantic search |
| GET | `/api/cross-check` | Compare invoices that appear in more than one document |
| GET | `/api/stats` | Counts for the dashboard |

## Tests and evaluation

```bash
cd backend
pytest                                   # 64 tests, about 20 seconds
python scripts/make_dataset.py           # writes ../dataset
python scripts/evaluate.py               # writes ../docs/evaluation.md
LLM_PROVIDER=gemini python scripts/evaluate.py --report ../docs/evaluation_llm.md --json ../docs/evaluation_llm.json
```

Latest run: [docs/test-results.md](docs/test-results.md).

## Project layout

```
backend/
  app/
    main.py            API routes
    models.py          database tables
    jobs.py            background queue (Redis, or a thread pool)
    search.py          keyword filters and semantic search
    pipeline/
      loaders.py       file type checks, PDF, OCR, Excel, CSV
      ocr.py           image clean-up, OCR, reading order
      segment.py       split batch PDFs into invoices
      extract.py       rule-based extraction, grounding, spreadsheet columns
      llm.py           Gemini / OpenAI extraction
      validate.py      business rules and cross verification
      embed.py         embeddings
      process.py       the job that ties it all together
  prompts/             the LLM prompt
  scripts/             dataset generator and evaluation
  tests/
frontend/              Next.js app
docs/                  architecture, database, evaluation, test results
```

More detail: [architecture and design decisions](docs/architecture.md),
[database schema](docs/database.md), [AI disclosure](AI_DISCLOSURE.md).

## Known limits

- Money is stored as float with a 2-cent tolerance. A production ledger should use `NUMERIC`.
- One shared API key instead of user accounts.
- Handwritten invoices are not supported by the OCR model.
- Ledger columns are matched by header name. A sheet with unusual headers is kept for search
  but produces no invoices.
