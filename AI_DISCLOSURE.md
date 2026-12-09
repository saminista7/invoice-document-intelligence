# AI-assisted development

The assignment asks for the AI prompts used and a disclosure of AI-assisted development, so here it is.

## How AI was used

I built this project with an AI coding assistant. It wrote most of the code, the tests and the
first drafts of the docs. My part was deciding what to build, setting the rules it had to
follow, running everything, reading the real output, and asking for fixes when something was
wrong or the numbers did not hold up.

I planned the work as the phase prompts below. In practice some phases were done together in
one session, so treat the list as what I asked for, not a word-for-word log. Where the build
ended up different from my first plan, the prompt is edited to match what was built.

## AI inside the product

The application itself can use an LLM (Gemini or OpenAI) for invoice extraction. It is
optional: with `LLM_PROVIDER=none` everything runs on the rule-based extractor. The exact
prompt is in [`backend/prompts/extract_invoice.md`](backend/prompts/extract_invoice.md).

## Prompts

Phase 0 - understand the assignment and make a plan

```
I have a five day assignment to build an AI powered Document Intelligence System.

First read the full assignment requirements I shared and inspect the current repo. Understand what is already there. Dont start coding yet.

Act as a senior AI engineer and help me build this step by step. I want to keep the implementation practical and not overcomplicate things.

The system needs to accept PDF, JPG, PNG, TIFF, XLSX, XLS and CSV files. It should extract text from digital PDFs and use OCR for scanned PDFs and images. It should extract invoice information using an LLM, validate financial calculations, detect duplicate invoices, provide APIs for upload, status, results, search, corrections and reprocessing, store document details and processing history, support keyword and semantic search, and have a Next.js interface for upload, review and search. We also need automated tests and an evaluation report.

Preferred stack is Next.js with TypeScript (plain css is fine dont need tailwind for this), Python and FastAPI, PostgreSQL, Redis and a job queue (celery or something lighter like rq), PyMuPDF, PaddleOCR or Tesseract, pandas and openpyxl, an LLM API with json output, pgvector and pytest.

You can suggest a simpler option if there's a good reason. Explain the tradeoff. also i want it to run on a laptop without docker too, reviewers might not have docker

Before coding give me a simple system architecture, the folder structure, database schema and relationships, main API endpoints, document processing flow, background job flow, testing approach, a realistic five day plan and the main technical risks and how you'd handle them.

Break the work into small phases. For each phase tell me what we're building, why, which files will change, how we'll test it and what done means.

Keep it practical. No unnecessary microservices or overengineering. Dont write implementation code yet. Wait for me to approve the plan.
```

What came out of the plan: RQ instead of Celery (same job, much less setup), RapidOCR instead
of PaddleOCR or Tesseract (it runs PaddleOCR's models on ONNX and installs with pip, no system
package), and SQLite plus a thread pool as the fallback when Postgres and Redis are not there.

Phase 1 - project setup and foundation

```
Lets implement Phase 1 now using the architecture we agreed on.

Set up FastAPI, Next.js with TypeScript, PostgreSQL with pgvector, SQLAlchemy models, Redis and RQ workers, environment variable management, a basic health check endpoint and Docker Compose for local development. if theres no postgres or redis it should fall back to sqlite and a thread pool so it still runs. just create the tables from the models for now, no alembic.

Keep the code organised. Have separate modules for API routes, database models, schemas, document processing, AI extraction, validation, background jobs and tests.

Use clear names and keep config in environment variables. Dont hardcode API keys or passwords. Add a useful .env.example.

Don't implement document processing yet.

After setup, start the services and check that the backend, frontend, database, Redis and health endpoint all work. Fix any errors before saying the phase is complete. Tell me what you changed and how I can run it.
```

Phase 2A - plan document ingestion and processing

```
Before coding the document processing part, inspect the current code and make a plan for this phase.

We need to accept PDF, JPG, PNG, TIFF, XLSX, XLS and CSV.

It should handle digital PDFs, scanned PDFs, multi page PDFs, large PDFs around 1000 pages, spreadsheets with multiple sheets, poor image quality, empty files and corrupted files.

Design a pipeline that detects the file type and uses the right extraction method. check the first bytes too not just the extension, a renamed txt file shouldnt crash a parser.

For PDFs, first check if the PDF has extractable text. Use PyMuPDF for digital text extraction and OCR for scanned pages or pages with very little extractable text. Support mixed PDFs where some pages are digital and others scanned. go page by page and report progress so a 1000 page pdf shows where its at. Dont send a whole large document to the LLM in one request. batch pdfs can have many invoices so split them.

For images, use OCR and apply basic image preprocessing when needed. tilted scans too.

For spreadsheets, read all sheets, keep sheet names and row/column references where possible, and handle empty cells and malformed files.

Also think about file validation, file size limits, temporary files, processing status, errors and retries.

Explain the design and which files you plan to create or change. Dont implement anything yet. Wait for my approval.
```

Phase 2B - implement document processing

```
Implement the document ingestion and processing design we approved.

Create separate modules for file type checks, PDF extraction, image OCR, spreadsheet parsing and splitting batch pdfs into invoices.

Use PyMuPDF for digital PDF text. Use OCR for scanned PDF pages and images. Support mixed digital and scanned PDFs. Go page by page with progress. Read every spreadsheet sheet. Keep page numbers, sheet names and source references where possible. Handle corrupted, empty and unsupported files without crashing the whole app, they should fail with a clear reason. Record extraction errors and return a consistent extraction result structure.

Dont add LLM invoice extraction yet. That comes in the next phase.

Add unit tests with sample files for each supported format. Include multi page PDFs, scanned PDFs, mixed PDFs, multiple spreadsheet sheets, empty files, corrupted files and poor quality images.

Run the tests, fix failures and show me the results. Also explain how I can test each file type myself.
```

Phase 3A - plan AI invoice extraction

```
Before coding, plan the AI information extraction module.

The input will be the text and spreadsheet data extracted in Phase 2.

We need invoice number, invoice date, supplier name, customer name, subtotal, tax, total, currency and line items. Each line item should have description, quantity, unit price and amount.

The llm should return json only, clean and check it before saving. Missing values must be null, dont guess. Uncertain values should have a confidence. Keep source references like page number or spreadsheet location where possible. It has to handle different invoice layouts. For long documents split into invoices first and extract each one on its own, and cap the text we send. Avoid unnecessary LLM calls, spreadsheet ledgers can be read by column names no need for llm there. Handle API failures, timeouts, rate limits and invalid responses. Keep the provider configurable (gemini or openai) and if theres no key or the llm fails fall back to a rule based extractor so it still works.

one more thing. after extraction every value should be checked against the actual document text. if its not in the text remove it and mark for review. the llm cant be trusted to not invent stuff

Explain how you will combine information from multiple pages into one invoice record and avoid duplicate line items.

Dont implement yet. Show me the design and wait for approval.
```

Phase 3B - implement AI invoice extraction

```
Implement the AI extraction module we approved.

Create the llm service that takes the extracted document content and returns structured invoice data, and the rules extractor with the same output shape.

Use json output and check it. Missing information must be null. Never invent invoice values. Include confidence scores. Keep page or spreadsheet source references where possible. pages without an invoice number like terms pages stay with the invoice before them. Handle invalid JSON, API errors and timeouts. Keep the LLM service separate from the document extraction service.

Add automated tests using sample invoice text and mocked LLM responses. include one where the mocked llm invents a value and make sure it gets removed.

Test complete invoices, missing fields, multiple page invoices, multiple line items, invalid LLM responses and API failures.

Dont claim any extraction accuracy yet. We will measure it later using a labeled dataset.

Run the tests and fix the failures. Show me a few example JSON outputs too.
```

Phase 4A - plan financial validation

```
Before implementation, plan the financial validation module.

It needs to identify missing required fields, invalid numeric values, differences between line item totals and subtotal, differences between subtotal plus tax and invoice total, quantity x price not matching the line amount, and duplicate invoices.

For duplicate detection use invoice number and supplier across different documents. Dont assume matching invoice numbers alone always mean a duplicate. a ledger row matching a pdf is normal thats not a duplicate. flag both copies not just the second one. also catch the exact same file uploaded twice.

Each validation issue should include error code, description, severity, related field, and the expected and actual value in the message.

invoices with errors get marked needs review. Use a configurable tolerance for rounding differences. Also explain what happens when some fields are missing and a calculation cannot be checked.

also we need cross verification. compare invoices that show up in more than one document, pdf vs pdf and pdf vs excel/csv, and list every difference.

Show me the proposed rules and test cases first. Dont code until I approve.
```

Phase 4B - implement financial validation

```
Implement the validation module we approved.

Validate required fields and numeric values. Recalculate line item totals. Compare line item totals with subtotal and compare subtotal plus tax with invoice total. Detect likely duplicate invoices. Support configurable rounding tolerance. Never silently change extracted values. Return structured validation issues and mark invoices for review.

Save validation results in the database.

Write tests for valid invoices, missing fields, incorrect calculations, duplicates and rounding differences.

Run the tests and show me the results. Make sure validation issues are clear enough for a user to understand.
```

Phase 5A - plan backend API and background processing

```
Plan the backend API and async processing workflow before coding.

We need REST APIs for uploading multiple documents, checking processing status, getting extracted results, searching documents, manually correcting extracted fields and reprocessing failed documents.

Use FastAPI, RQ and Redis.

The basic flow should be:
Upload -> file validation -> create database record -> queue background job -> document extraction -> AI extraction -> validation -> search index -> save results -> completed.

Upload should return quickly. OCR and LLM work should happen in background workers. Track processing status. Handle job failures and retries. Record processing history. Store error details. Allow failed jobs to be reprocessed.

Plan the database updates and API response formats too.

Dont implement yet. Show me the API design and workflow first, then wait for approval.
```

Phase 5B - implement API and background processing

```
Implement the API and background workflow we approved.

Endpoints: POST /api/documents for upload (multiple files), GET /api/documents, GET /api/documents/{id} with its invoices issues and history, GET /api/documents/{id}/status, GET /api/documents/{id}/file, POST /api/documents/{id}/reprocess, POST /api/documents/reprocess-failed, DELETE /api/documents/{id}, GET /api/invoices for keyword search and filters, GET /api/invoices/{id}, PATCH /api/invoices/{id} for corrections (per invoice not per document since one document can have many invoices), GET /api/search for semantic, GET /api/cross-check and GET /api/stats.

Use RQ with Redis for background tasks.

The upload endpoint should validate file type and size, store the file safely under a random name, create a database record, queue the processing task and return the document ID with its initial status.

The worker should run the full processing pipeline. Update the status at each stage and save extracted text, invoice data, validation issues and processing history.

Use proper HTTP status codes. Validate API inputs. Handle failed jobs and retries. Avoid exposing internal exception details to users. add an optional api key. Write API integration tests.

Run the backend and test the full upload to result flow. Fix any problems before moving on.
```

Phase 6A - plan keyword and semantic search

```
Plan the document search implementation first.

We need keyword search and semantic search.

Users should be able to search by invoice number, supplier, customer, invoice date, currency, total amount and extracted document text.

Use PostgreSQL for structured filters. Evaluate pgvector for semantic search. use a local embedding model so we dont pay per document or send text out just for search.

Plan database indexes, search filters, pagination, embedding generation, document chunking, similarity search and how search results link back to the original document.

Keep it simple. Dont add a separate vector database unless there's a clear reason.

Show me the design and wait for approval before coding.
```

Phase 6B - implement search

```
Implement the search functionality we approved.

Add keyword search across invoice fields and extracted text. Add filters for supplier, customer, invoice date, currency, amount and needs review. Add pagination. Implement semantic search using the selected embedding approach. Store embeddings in pgvector, on sqlite just keep them as json. Return relevant document references and matching information. Handle empty queries and invalid filters.

Write tests for keyword search, filters and semantic search.

Make sure every result links to the correct document. Run the tests and show the results.
```

Phase 7 - build the frontend

```
Build the Next.js frontend using the backend APIs we already have.

I want a simple, clean and professional document intelligence dashboard.

Upload page with the counts on top (documents, invoices, needs review), multiple file upload with drag and drop, show the supported file types, and the document list under it with live status and page progress and the error when something fails.

Document page with the extracted invoice info, line items, link to the original file, validation issues, confidence and processing history. users should be able to correct values there and save through the api, show old value and new value, and validation runs again after saving.

Then an invoices list with keyword search and filters, a semantic search page, and a cross check page that shows differences between documents.

Use TypeScript and reusable components. Add proper loading, empty and error states. Make it responsive.

Connect everything to the actual backend. Dont use hardcoded mock data in the final app.

Start with the main user flow. No need for fancy animations or complicated UI. Test the main user journeys when done. in a real browser please
```

Phase 8A - plan testing and evaluation

```
Plan the full testing and evaluation phase before implementing it.

We need tests for digital PDF extraction, scanned PDF OCR, image OCR, Excel parsing, CSV parsing, multi page documents, AI invoice extraction, financial validation, duplicate detection, API endpoints, manual corrections, search and failure scenarios.

We also need a small labeled evaluation dataset. We'll need ground truth invoice records so we can compare the system's output with the correct values. real invoices cant be published so generate them, but make it hard: low res scans, noise, blur, rotation, jpeg artifacts, different layouts, different date and currency formats, batch pdfs, ledgers, broken files, and some planted mistakes. keep one layout out completely while building so we get an honest number for layouts it never saw.

Define how to measure field level extraction accuracy, accuracy on the held out layout separately, line item accuracy, whether validation caught the planted mistakes, processing time, and document success and failure rate. Explain how each one is calculated.

Dont make up results or claim accuracy without actually running the evaluation.

Show me the test plan and evaluation method first. Wait for approval before coding.
```

Phase 8B - implement tests and evaluation

```
Implement the testing and evaluation plan we approved.

Complete the missing unit tests. Add API tests. Test failures and reprocessing. Test OCR and spreadsheet parsing. Test manual corrections and search.

Create the labeled evaluation dataset. Compare actual extraction results with the ground truth. Calculate field level accuracy. Measure processing time. Calculate document success and failure rates.

Generate an evaluation report with dataset size and composition, test environment, extraction accuracy by field, overall extraction accuracy, average processing time, success rate, failure rate and known limitations. one report for rules only and one with the llm.

Clearly separate mocked tests from real OCR and LLM evaluations.

Dont fabricate any metrics. If something couldn't be tested, say so clearly.

Run the test suite, fix failures where possible and save the results.
```

Phase 9 - final integration and submission

```
We are getting ready to submit the assignment.

Review the whole repo against the original assignment requirements.

Check that all supported file formats work, digital and scanned PDFs are handled, large PDFs go page by page, spreadsheet parsing works across multiple sheets, AI extraction returns structured JSON, missing information is not invented, financial validation works, duplicate detection works, background processing works, API endpoints work, keyword and semantic search work, manual corrections work, frontend uses the actual backend and automated tests run successfully.

Fix critical integration problems.

Then prepare the README with setup instructions, architecture diagram, database schema diagram, API docs, env example, test results, evaluation report, known limitations and a script for recording the walkthrough.

Make sure another developer can run the project by following the README.

Dont say a feature works unless you have actually tested it.

At the end, give me a checklist showing each assignment requirement as Complete, Partially complete or Incomplete.
```

Prompts I reused between phases

```
Before moving to the next phase, run the relevant tests, fix any failures and show me the results. Dont assume something works just because you implemented it.
```

```
Stop before coding. Go into planning mode and inspect the current implementation first.

Explain the changes you want to make, which files will be affected, the technical decisions, edge cases and how you plan to test everything.

Wait for my approval before implementing.
```

```
Keep the implementation simple and practical. Avoid unnecessary abstractions, extra services, duplicate code and premature optimization.

Prefer readable code and working functionality over clever architecture. If something can be done with a simpler approach, use that and explain why.
```

```
After completing this task, explain what you changed, how it works, which files were affected, how I can test it and what limitations are still there.

Keep the explanation easy to understand but technically accurate.
```

Follow ups after looking at real output

```
everything is 100%?? that just means the rules fit the layouts you wrote them for. thats not a real number. add a layout you never touch while building and report that separately
```

```
why is the subtotal 9.38 on this scan. its 10,789.38 on the invoice
```

```
dates are missing on the scanned ones but fine on digital. check the ocr text
```

```
the tilted scan is mixing the columns up, supplier name has the customer in it
```

```
most invoices in the llm run fell back to rules. why? check the logs
```

```
duplicate is only flagged on the second copy. the first one could be the wrong one too, flag both
```

```
npm audit shows vulnerabilities in next. upgrade it and make sure nothing breaks
```

## What I checked myself

I ran the full test suite and both evaluations and read the results, and used the web app end
to end in a browser: uploads, progress, review and correction, search and cross-check.
