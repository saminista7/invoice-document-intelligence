# Evaluation report

Extractor: **gemini**. All numbers below were measured by `scripts/evaluate.py` on the dataset made by `scripts/make_dataset.py` (seed 7). Re-run both to reproduce.

## Summary

| Metric | Result |
|---|---|
| Documents processed | 53 (53 pages or sheets) |
| Document success rate | 100.0% |
| Document failure rate | 0.0% |
| Corrupted files rejected cleanly | 2/2 |
| Invoices found / expected | 93/93 |
| Field accuracy, known layouts | 100.0% |
| Field accuracy, held-out layout (9 invoices) | 91.7% |
| Invoices extracted by | llm: 22, rules: 31, table: 40 |
| Line items fully correct | 98.1% |
| Planted errors caught by validation | 100.0% |
| Clean invoices wrongly sent to review | 10.2% |
| Planted ledger mismatch caught by cross-check | yes |
| Processing time per document | mean 8.21s, median 8.44s, p95 10.23s |
| Total processing time | 435.0s |

## Accuracy per field

| Field | Accuracy | Invoices |
|---|---|---|
| invoice_number | 100.0% | 84 |
| invoice_date | 100.0% | 84 |
| supplier_name | 100.0% | 84 |
| customer_name | 100.0% | 84 |
| subtotal | 100.0% | 84 |
| tax | 100.0% | 84 |
| total | 100.0% | 84 |
| currency | 100.0% | 84 |

## Held-out layout, accuracy per field

| Field | Accuracy |
|---|---|
| invoice_number | 100.0% |
| invoice_date | 33.3% |
| supplier_name | 100.0% |
| customer_name | 100.0% |
| subtotal | 100.0% |
| tax | 100.0% |
| total | 100.0% |
| currency | 100.0% |

## Accuracy and speed per input type

| Input | Field accuracy | Mean time |
|---|---|---|
| csv | 100.0% | 0.06s |
| jpg | 100.0% | 8.72s |
| pdf | 100.0% | 6.18s |
| png | 100.0% | 8.45s |
| scan_pdf | 100.0% | 10.38s |
| tiff | 100.0% | 9.13s |
| xlsx | 100.0% | 0.51s |

## Where it went wrong (sample)

- [held-out] holdout_01_scan_pdf.pdf invoice_date: expected '2026-06-03', got None
- [held-out] holdout_02_png.png invoice_date: expected '2026-08-06', got None
- [held-out] holdout_04_scan_pdf.pdf invoice_date: expected '2026-07-06', got None
- [held-out] holdout_05_png.png invoice_date: expected '2026-05-11', got None
- [held-out] holdout_07_scan_pdf.pdf invoice_date: expected '2026-08-31', got None
- [held-out] holdout_08_png.png invoice_date: expected '2026-02-07', got None
