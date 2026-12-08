"""LLM extraction through Gemini or OpenAI, using plain HTTP calls.

The model gets the document text and the prompt in prompts/extract_invoice.md, and must
answer with JSON only. Its answer is still checked against the text afterwards
(see extract.ground), so a confident but wrong answer cannot slip through.
"""

import json
import threading
import time
from pathlib import Path

import httpx

from ..config import settings
from .extract import FIELDS, empty_result
from .normalize import parse_amount, parse_date

PROMPT = (Path(__file__).resolve().parents[2] / "prompts" / "extract_invoice.md").read_text(encoding="utf-8")
MAX_CHARS = 15000


class LLMError(Exception):
    pass


def extract_with_llm(text: str) -> dict:
    text = text[:MAX_CHARS]
    if settings.llm_provider == "gemini":
        raw = _gemini(text)
    elif settings.llm_provider == "openai":
        raw = _openai(text)
    else:
        raise LLMError(f"Unknown LLM provider: {settings.llm_provider}")
    return _clean(raw)


def _gemini(text: str) -> dict:
    if not settings.gemini_api_key:
        raise LLMError("GEMINI_API_KEY is not set")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    body = {
        "contents": [{"role": "user", "parts": [{"text": f"{PROMPT}\n\nDOCUMENT TEXT:\n{text}"}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    try:
        r = _post_with_retry(url, params={"key": settings.gemini_api_key}, json=body)
        content = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(content)
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError) as exc:
        raise LLMError(str(exc)) from exc


_lock = threading.Lock()
_last_call = 0.0


def _wait_for_slot() -> None:
    """Keep under the provider's requests-per-minute limit, across all worker threads."""
    global _last_call
    if settings.llm_requests_per_minute <= 0:
        return
    gap = 60.0 / settings.llm_requests_per_minute
    with _lock:
        wait = _last_call + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()


def _post_with_retry(url: str, attempts: int = 4, **kwargs) -> httpx.Response:
    """Rate limits (429) and overloaded servers (5xx) are common; wait and try again."""
    for attempt in range(attempts):
        _wait_for_slot()
        r = httpx.post(url, timeout=settings.llm_timeout_s, **kwargs)
        if r.status_code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
            r.raise_for_status()
            return r
        time.sleep((15 if r.status_code == 429 else 2) * 2**attempt)
    raise LLMError("unreachable")


def _openai(text: str) -> dict:
    if not settings.openai_api_key:
        raise LLMError("OPENAI_API_KEY is not set")
    body = {
        "model": settings.openai_model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"DOCUMENT TEXT:\n{text}"},
        ],
    }
    try:
        r = _post_with_retry(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json=body,
        )
        return json.loads(r.json()["choices"][0]["message"]["content"])
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError) as exc:
        raise LLMError(str(exc)) from exc


def _clean(raw: dict) -> dict:
    """Coerce the model's answer into our types. Anything odd becomes None."""
    if not isinstance(raw, dict):
        raise LLMError("The model did not return a JSON object")
    out = empty_result()
    for field in FIELDS:
        value = raw.get(field)
        if value in ("", "null", "N/A", "unknown"):
            value = None
        if field in ("subtotal", "tax", "total"):
            value = parse_amount(value)
        elif field == "invoice_date":
            value = parse_date(value)
        elif field == "currency" and value:
            value = str(value).upper()[:3]
        elif value is not None:
            value = str(value).strip()[:255]
        out[field] = value

    for item in raw.get("line_items") or []:
        if isinstance(item, dict) and item.get("description"):
            out["line_items"].append(
                {
                    "description": str(item["description"])[:255],
                    "quantity": parse_amount(item.get("quantity")),
                    "unit_price": parse_amount(item.get("unit_price")),
                    "amount": parse_amount(item.get("amount")),
                }
            )

    conf = raw.get("confidence") or {}
    out["confidence"] = {
        f: float(conf.get(f, 0.8)) for f in FIELDS if out[f] is not None and isinstance(conf.get(f, 0.8), (int, float))
    }
    if out["line_items"]:
        out["confidence"]["line_items"] = 0.8
    return out
