# Test results

Run on 2026-12-10 with `pytest -v` from `backend/` (Windows 11, Python 3.11).

```
tests/test_api.py::test_health  ok
tests/test_api.py::test_upload_several_files_and_read_results  ok
tests/test_api.py::test_unsupported_type_is_rejected  ok
tests/test_api.py::test_corrupted_file_is_stored_as_failed_and_can_be_retried  ok
tests/test_api.py::test_fake_extension_is_caught_at_upload  ok
tests/test_api.py::test_file_too_large  ok
tests/test_api.py::test_manual_correction_is_audited_and_revalidated  ok
tests/test_api.py::test_correction_rejects_bad_values  ok
tests/test_api.py::test_keyword_filters  ok
tests/test_api.py::test_semantic_search_returns_ranked_results  ok
tests/test_api.py::test_cross_check_endpoint  ok
tests/test_api.py::test_reprocess_failed_endpoint  ok
tests/test_api.py::test_api_key_is_enforced_when_configured  ok
tests/test_api.py::test_reset_is_off_by_default_and_clears_everything_when_on  ok
tests/test_extract.py::test_rules_on_a_digital_invoice  ok
tests/test_extract.py::test_rules_on_ocr_text_without_spaces  ok
tests/test_extract.py::test_missing_values_stay_empty  ok
tests/test_extract.py::test_grounding_drops_values_that_are_not_in_the_text  ok
tests/test_extract.py::test_llm_answer_is_grounded_and_gaps_filled_from_rules  ok
tests/test_extract.py::test_llm_failure_falls_back_to_rules  ok
tests/test_extract.py::test_spreadsheet_columns_are_matched_by_name  ok
tests/test_extract.py::test_sheet_without_invoice_columns_is_ignored  ok
tests/test_extract.py::test_batch_pdf_is_split_into_invoices  ok
tests/test_loaders.py::test_detect_type_checks_content_not_just_extension  ok
tests/test_loaders.py::test_digital_pdf_uses_text_layer_without_ocr  ok
tests/test_loaders.py::test_scanned_pdf_goes_through_ocr  ok
tests/test_loaders.py::test_image_ocr_with_tilt  ok
tests/test_loaders.py::test_multipage_tiff  ok
tests/test_loaders.py::test_excel_reads_every_sheet  ok
tests/test_loaders.py::test_csv_with_semicolons  ok
tests/test_loaders.py::test_corrupted_files_raise_a_clear_error[broken.pdf-pdf-data0]  ok
tests/test_loaders.py::test_corrupted_files_raise_a_clear_error[broken.png-image-\x89PNG\r\n\x1a\njunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunk]  ok
tests/test_loaders.py::test_corrupted_files_raise_a_clear_error[broken.xlsx-xlsx-PK\x03\x04junkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunkjunk]  ok
tests/test_loaders.py::test_corrupted_files_raise_a_clear_error[empty.csv-csv-]  ok
tests/test_normalize.py::test_parse_amount[1,234.50-1234.5]  ok
tests/test_normalize.py::test_parse_amount[$ 1,234.50-1234.5]  ok
tests/test_normalize.py::test_parse_amount[1.234,50-1234.5]  ok
tests/test_normalize.py::test_parse_amount[12,50-12.5]  ok
tests/test_normalize.py::test_parse_amount[10.789.38-10789.38]  ok
tests/test_normalize.py::test_parse_amount[(120.00)--120.0]  ok
tests/test_normalize.py::test_parse_amount[EUR808.95-808.95]  ok
tests/test_normalize.py::test_parse_amount[1500-1500.0]  ok
tests/test_normalize.py::test_parse_amount[-None]  ok
tests/test_normalize.py::test_parse_amount[n/a-None]  ok
tests/test_normalize.py::test_parse_amount[None-None]  ok
tests/test_normalize.py::test_parse_date[2026-03-05-2026-03-05]  ok
tests/test_normalize.py::test_parse_date[05/03/2026-2026-03-05]  ok
tests/test_normalize.py::test_parse_date[15 August 2026-2026-08-15]  ok
tests/test_normalize.py::test_parse_date[27October2026-2026-10-27]  ok
tests/test_normalize.py::test_parse_date[March 5, 2026-2026-03-05]  ok
tests/test_normalize.py::test_parse_date[not a date-None]  ok
tests/test_normalize.py::test_parse_date[31/02/2026-None]  ok
tests/test_normalize.py::test_parse_date[1850-01-01-None]  ok
tests/test_normalize.py::test_detect_currency  ok
tests/test_validate.py::test_clean_invoice_has_no_issues  ok
tests/test_validate.py::test_total_must_equal_subtotal_plus_tax  ok
tests/test_validate.py::test_rounding_is_tolerated  ok
tests/test_validate.py::test_line_items_must_add_up  ok
tests/test_validate.py::test_line_item_math  ok
tests/test_validate.py::test_missing_and_invalid_values  ok
tests/test_validate.py::test_future_date_is_a_warning  ok
tests/test_validate.py::test_duplicates_are_flagged_on_both_copies  ok
tests/test_validate.py::test_ledger_row_matching_a_pdf_is_not_a_duplicate  ok
tests/test_validate.py::test_cross_check_finds_ledger_disagreement  ok

64 passed, 2 warnings in 17.03s
```
