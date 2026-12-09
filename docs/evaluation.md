# Evaluation report

Extractor: **rules**. All numbers below were measured by `scripts/evaluate.py` on the dataset made by `scripts/make_dataset.py` (seed 7). Re-run both to reproduce.

## Summary

| Metric | Result |
|---|---|
| Documents processed | 53 (53 pages or sheets) |
| Document success rate | 100.0% |
| Document failure rate | 0.0% |
| Corrupted files rejected cleanly | 2/2 |
| Invoices found / expected | 93/93 |
| Field accuracy, known layouts | 100.0% |
| Field accuracy, held-out layout (9 invoices) | 62.5% |
| Invoices extracted by | rules: 53, table: 40 |
| Line items fully correct | 98.1% |
| Planted errors caught by validation | 100.0% |
| Clean invoices wrongly sent to review | 13.6% |
| Planted ledger mismatch caught by cross-check | yes |
| Processing time per document | mean 1.61s, median 1.71s, p95 2.64s |
| Total processing time | 85.3s |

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
| invoice_date | 100.0% |
| supplier_name | 100.0% |
| customer_name | 100.0% |
| subtotal | 0.0% |
| tax | 0.0% |
| total | 0.0% |
| currency | 100.0% |

## Accuracy and speed per input type

| Input | Field accuracy | Mean time |
|---|---|---|
| csv | 100.0% | 0.07s |
| jpg | 100.0% | 1.69s |
| pdf | 100.0% | 0.03s |
| png | 100.0% | 1.72s |
| scan_pdf | 100.0% | 3.08s |
| tiff | 100.0% | 1.89s |
| xlsx | 100.0% | 0.30s |

## Where it went wrong (sample)

- [held-out] holdout_00_pdf.pdf subtotal: expected 2871.12, got None
- [held-out] holdout_00_pdf.pdf tax: expected 287.11, got 2871.12
- [held-out] holdout_00_pdf.pdf total: expected 3158.23, got 2871.12
- [held-out] holdout_01_scan_pdf.pdf subtotal: expected 1881.89, got None
- [held-out] holdout_01_scan_pdf.pdf tax: expected 282.28, got None
- [held-out] holdout_01_scan_pdf.pdf total: expected 2164.17, got 1881.89
- [held-out] holdout_02_png.png subtotal: expected 9427.94, got None
- [held-out] holdout_02_png.png tax: expected 707.1, got None
- [held-out] holdout_02_png.png total: expected 10135.04, got 9427.94
- [held-out] holdout_03_pdf.pdf subtotal: expected 2544.41, got None
- [held-out] holdout_03_pdf.pdf tax: expected 381.66, got 2544.41
- [held-out] holdout_03_pdf.pdf total: expected 2926.07, got 2544.41
- [held-out] holdout_04_scan_pdf.pdf subtotal: expected 300.8, got None
- [held-out] holdout_04_scan_pdf.pdf tax: expected 15.04, got None
- [held-out] holdout_04_scan_pdf.pdf total: expected 315.84, got 300.8
- [held-out] holdout_05_png.png subtotal: expected 1926.06, got None
- [held-out] holdout_05_png.png tax: expected 288.91, got None
- [held-out] holdout_05_png.png total: expected 2214.97, got 1926.06
- [held-out] holdout_06_pdf.pdf subtotal: expected 2993.48, got None
- [held-out] holdout_06_pdf.pdf tax: expected 299.35, got 2993.48
- [held-out] holdout_06_pdf.pdf total: expected 3292.83, got 2993.48
- [held-out] holdout_07_scan_pdf.pdf subtotal: expected 9659.44, got None
- [held-out] holdout_07_scan_pdf.pdf tax: expected 724.46, got None
- [held-out] holdout_07_scan_pdf.pdf total: expected 10383.9, got 9659.44
- [held-out] holdout_08_png.png subtotal: expected 5042.62, got None
- [held-out] holdout_08_png.png tax: expected 378.2, got None
- [held-out] holdout_08_png.png total: expected 5420.82, got 5042.62
