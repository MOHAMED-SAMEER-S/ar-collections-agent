"""LLM access with graceful degradation.

Groq (primary, fast + free tier)  ->  Gemini (fallback)  ->  None (agents use deterministic rules)

Every agent is written so that `None` is a valid answer: the system keeps working
without any API key, which is what the tests and CI rely on.
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache
from typing import TypeVar

from pydantic import BaseModel

from app.config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def configure_tracing() -> None:
    """Enable LangSmith tracing for every LangChain/LangGraph call when a key is present."""
    s = get_settings()
    if s.langsmith_tracing and s.langsmith_api_key:
        os.environ.setdefault("LANGSMITH_TRACING", "true")
        os.environ.setdefault("LANGSMITH_API_KEY", s.langsmith_api_key)
        os.environ.setdefault("LANGSMITH_PROJECT", s.langsmith_project)


@lru_cache
def get_chat_model():
    s = get_settings()
    models = []
    if s.groq_api_key:
        from langchain_groq import ChatGroq

        models.append(ChatGroq(model=s.groq_model, api_key=s.groq_api_key, temperature=s.llm_temperature,
                               max_retries=2, timeout=30))
    if s.google_api_key:
        from langchain_google_genai import ChatGoogleGenerativeAI

        models.append(ChatGoogleGenerativeAI(model=s.gemini_model, google_api_key=s.google_api_key,
                                             temperature=s.llm_temperature, max_retries=2))
    if not models:
        return None
    primary, *fallbacks = models
    return primary.with_fallbacks(fallbacks) if fallbacks else primary


def llm_available() -> bool:
    return get_chat_model() is not None


def llm_text(system: str, user: str) -> str | None:
    model = get_chat_model()
    if model is None:
        return None
    try:
        from langchain_core.messages import HumanMessage, SystemMessage

        resp = model.invoke([SystemMessage(system), HumanMessage(user)])
        return str(resp.content).strip()
    except Exception as exc:  # network, quota, etc. -> deterministic fallback
        log.warning("LLM text call failed, using fallback: %s", exc)
        return None


def llm_structured(schema: type[T], system: str, user: str) -> T | None:
    s = get_settings()
    candidates = []
    if s.groq_api_key or s.google_api_key:
        model = get_chat_model()
        # with_fallbacks objects don't expose with_structured_output; use each model directly
        inner = [model.runnable, *model.fallbacks] if hasattr(model, "fallbacks") else [model]
        candidates = inner
    from langchain_core.messages import HumanMessage, SystemMessage

    for m in candidates:
        try:
            return m.with_structured_output(schema).invoke([SystemMessage(system), HumanMessage(user)])
        except Exception as exc:
            log.warning("Structured LLM call failed on %s: %s", type(m).__name__, exc)
    return None
