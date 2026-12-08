"""Split a long PDF into separate invoices.

Batch scans often hold many invoices back to back. A new invoice starts on a page
that shows an invoice number different from the one we are currently collecting.
Pages without an invoice number (continuation pages, terms and conditions) stay
with the invoice before them.
"""

import re

from .loaders import Page
from .normalize import norm_invoice_number

NUMBER_RE = re.compile(
    r"(?:invoice|inv|bill)\s*(?:no\.?|number|num|#|id)\s*[:#.\-]?\s*([A-Z0-9][A-Z0-9\-/_.]{1,30})", re.I
)


def split_invoices(pages: list[Page]) -> list[tuple[list[int], str]]:
    groups: list[tuple[list[int], list[str], str | None]] = []
    for page in pages:
        m = NUMBER_RE.search(page.text)
        number = norm_invoice_number(m.group(1)) if m and re.search(r"\d", m.group(1)) else None
        if groups and (number is None or number == groups[-1][2] or groups[-1][2] is None):
            nums, texts, current = groups[-1]
            nums.append(page.number)
            texts.append(page.text)
            if current is None and number:
                groups[-1] = (nums, texts, number)
        else:
            groups.append(([page.number], [page.text], number))
    return [(nums, "\n\n".join(texts)) for nums, texts, _ in groups]


def page_label(numbers: list[int]) -> str:
    if len(numbers) == 1:
        return f"page {numbers[0]}"
    return f"pages {numbers[0]}-{numbers[-1]}"
