"""Contract Agent: RAG over the customer's own contract to find the terms that matter.

Retrieval is customer-scoped (no cross-customer leakage). Extraction uses the LLM with
structured output when available, validated against regex extraction from the retrieved
text; with no LLM, the regex extraction is used directly. Every term carries a citation.
"""
from __future__ import annotations

import re

from pydantic import BaseModel, Field

from app.db.session import session_scope
from app.llm.client import llm_structured
from app.rag.retriever import Hit, retrieve

QUERIES = {
    "payment_terms": "invoices payable within days of invoice date net payment terms",
    "late_fee": "late payment charge percent per month overdue balance",
    "credit_limit": "credit limit suspend deliveries outstanding balance overdue",
    "discount": "early payment discount settled within days",
    "disputes": "notify disputed invoice in writing within days of receipt",
    "payment_plan": "instalment plan overdue balances approval finance manager",
}

PATTERNS = {
    "net_days": (r"payable within (\d+) days", int),
    "late_fee_pct": (r"late payment charge of ([\d.]+)% per month", str),
    "credit_limit": (r"credit limit of BHD ([\d,]+\.\d{3})", lambda v: v.replace(",", "")),
    "suspend_after_days": (r"more than (\d+) days overdue", int),
    "early_discount_pct": (r"discount of ([\d.]+)%", str),
    "dispute_window_days": (r"within (\d+) days of receipt", int),
}


class ContractTerms(BaseModel):
    net_days: int | None = Field(None, description="Payment term in days (Net X)")
    late_fee_pct: str | None = Field(None, description="Late payment charge, percent per month")
    credit_limit: str | None = Field(None, description="Credit limit in BHD, digits only")
    suspend_after_days: int | None = None
    early_discount_pct: str | None = None
    dispute_window_days: int | None = None


def regex_extract(hits: list[Hit]) -> tuple[dict, dict]:
    terms, cites = {}, {}
    for key, (pattern, cast) in PATTERNS.items():
        for h in hits:
            m = re.search(pattern, h.text)
            if m:
                terms[key] = cast(m.group(1))
                cites[key] = h.citation()
                break
    return terms, cites


def contract_agent(state: dict) -> dict:
    cid = state["customer_id"]
    with session_scope() as s:
        seen, hits = set(), []
        for q in QUERIES.values():
            for h in retrieve(s, cid, q, k=2):
                if h.chunk_id not in seen:
                    seen.add(h.chunk_id)
                    hits.append(h)
    if not hits:
        return {"contract": {"found": False, "terms": {}, "citations": {}}, "steps": ["contract:none"]}

    terms, cites = regex_extract(hits)
    source = "regex"
    context = "\n".join(f"{h.citation()} {h.text}" for h in hits)
    llm_terms = llm_structured(
        ContractTerms,
        "Extract payment terms from the contract excerpts. Only use values that appear verbatim; use null if absent.",
        context,
    )
    if llm_terms is not None:
        source = "llm+regex"
        for k, v in llm_terms.model_dump().items():
            # trust the LLM only where regex found nothing (regex is verbatim by construction)
            if v is not None and k not in terms and str(v) in context:
                terms[k] = v
                cites[k] = "[LLM-extracted]"

    return {
        "contract": {"found": True, "terms": terms, "citations": cites, "source": source,
                     "chunks": [{"clause": h.clause, "page": h.page, "score": round(h.score, 3)} for h in hits]},
        "steps": [f"contract:{len(terms)} terms"],
    }
