import pytest

from app.pipeline.normalize import detect_currency, parse_amount, parse_date


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("1,234.50", 1234.5),
        ("$ 1,234.50", 1234.5),
        ("1.234,50", 1234.5),
        ("12,50", 12.5),
        ("10.789.38", 10789.38),  # OCR read the thousands comma as a dot
        ("(120.00)", -120.0),
        ("EUR808.95", 808.95),
        (1500, 1500.0),
        ("", None),
        ("n/a", None),
        (None, None),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("2026-03-05", "2026-03-05"),
        ("05/03/2026", "2026-03-05"),  # day first
        ("15 August 2026", "2026-08-15"),
        ("27October2026", "2026-10-27"),  # OCR dropped the spaces
        ("March 5, 2026", "2026-03-05"),
        ("not a date", None),
        ("31/02/2026", None),
        ("1850-01-01", None),
    ],
)
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_detect_currency():
    assert detect_currency("Total EUR808.95") == "EUR"
    assert detect_currency("Amount due: $120.00") == "USD"
    assert detect_currency("Grand total Tk 5,000") == "BDT"
    assert detect_currency("Total 120.00") is None
