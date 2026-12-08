"""Text embeddings for semantic search.

The default is a small local model (bge-small, 384 dimensions) through fastembed, which
runs on CPU with ONNX and needs no API key. If it cannot load (for example, no internet on
first run), a hashing embedder takes over so the system keeps working; search quality is
lower in that case, and the log says so.
"""

import hashlib
import logging
import re
from functools import lru_cache

import numpy as np

from ..config import settings

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _model():
    if settings.embedding_backend != "fastembed":
        return None
    try:
        from fastembed import TextEmbedding

        return TextEmbedding(settings.embedding_model, cache_dir=str(settings.model_cache_dir))
    except Exception as exc:
        log.warning("fastembed unavailable (%s); using hashing embeddings", exc)
        return None


def _hash_embed(text: str) -> np.ndarray:
    vec = np.zeros(settings.embedding_dim, dtype=np.float32)
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        h = int(hashlib.md5(token.encode()).hexdigest(), 16)
        vec[h % settings.embedding_dim] += 1.0 if (h >> 8) & 1 else -1.0
    norm = np.linalg.norm(vec)
    return vec / norm if norm else vec


def embed(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    model = _model()
    if model is not None:
        return [v.tolist() for v in model.embed(texts)]
    return [_hash_embed(t).tolist() for t in texts]


def chunk_text(text: str, size: int = 800, overlap: int = 100) -> list[str]:
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        return []
    chunks, start = [], 0
    while start < len(text):
        chunks.append(text[start : start + size])
        start += size - overlap
    return chunks
