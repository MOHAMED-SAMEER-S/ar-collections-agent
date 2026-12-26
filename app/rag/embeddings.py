"""Embeddings.

`hash`   - deterministic hashed bag-of-words + bigrams (no API key, used in tests/CI)
`gemini` - Google Gemini embeddings (free tier), truncated to EMBEDDING_DIM (Matryoshka)
"""
from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache

from app.config import get_settings

_TOKEN = re.compile(r"[a-z0-9\u0600-\u06ff]+")
_STOP = {"the", "of", "and", "a", "to", "in", "is", "be", "by", "or", "on", "for", "any", "all", "this", "shall", "with", "as", "an", "at", "are", "from"}


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _tokens(text: str) -> list[str]:
    toks = [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]
    # crude stemming so "payable"/"payment"/"paid" share a bucket
    stems = [t[:5] if len(t) > 5 else t for t in toks]
    return stems + [f"{a}_{b}" for a, b in zip(stems, stems[1:], strict=False)]


def hash_embed(text: str, dim: int | None = None) -> list[float]:
    dim = dim or get_settings().embedding_dim
    vec = [0.0] * dim
    for tok in _tokens(text):
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0 if (h >> 8) & 1 else -1.0
    return _normalize(vec)


@lru_cache
def _gemini():
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    s = get_settings()
    return GoogleGenerativeAIEmbeddings(model=s.gemini_embedding_model, google_api_key=s.google_api_key)


def embed_texts(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    if s.embeddings_provider == "gemini" and s.google_api_key:
        vecs = _gemini().embed_documents(texts)
        return [_normalize(list(v)[: s.embedding_dim]) for v in vecs]
    return [hash_embed(t) for t in texts]


def embed_query(text: str) -> list[float]:
    s = get_settings()
    if s.embeddings_provider == "gemini" and s.google_api_key:
        return _normalize(list(_gemini().embed_query(text))[: s.embedding_dim])
    return hash_embed(text)


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))
