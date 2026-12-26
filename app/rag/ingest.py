"""PDF -> clause-level chunks -> embeddings -> contract_chunks table."""
from __future__ import annotations

import re
from datetime import UTC, datetime

from pypdf import PdfReader
from sqlalchemy import delete, select

from app.config import ROOT_DIR
from app.db.models import Contract, ContractChunk
from app.db.session import session_scope
from app.rag.embeddings import embed_texts

CLAUSE_HEADING = re.compile(r"^\s*(\d{1,2})\.\s+([A-Z][A-Za-z &/-]{2,60})\s*$", re.M)


def split_clauses(page_text: str) -> list[tuple[str, str]]:
    """Split a page into (clause heading, clause text). Falls back to ~800-char windows."""
    matches = list(CLAUSE_HEADING.finditer(page_text))
    if not matches:
        text = " ".join(page_text.split())
        return [("Body", text[i : i + 800]) for i in range(0, len(text), 700) if text[i : i + 800].strip()]
    out = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(page_text)
        body = " ".join(page_text[m.end() : end].split())
        if body:
            out.append((f"{m.group(1)}. {m.group(2).strip()}", body))
    return out


def ingest_contract(contract_id: int) -> int:
    with session_scope() as s:
        contract = s.get(Contract, contract_id)
        path = ROOT_DIR / contract.file_path
        reader = PdfReader(str(path))
        rows: list[tuple[int, str, str]] = []
        for page_no, page in enumerate(reader.pages, start=1):
            for clause, text in split_clauses(page.extract_text() or ""):
                rows.append((page_no, clause, text))
        vectors = embed_texts([f"{c}: {t}" for _, c, t in rows])
        s.execute(delete(ContractChunk).where(ContractChunk.contract_id == contract_id))
        for (page_no, clause, text), vec in zip(rows, vectors, strict=True):
            s.add(ContractChunk(contract_id=contract_id, customer_id=contract.customer_id, page=page_no,
                                clause=clause, text=text, embedding=vec))
        contract.ingested_at = datetime.now(UTC)
        return len(rows)


def ingest_all_contracts() -> dict[int, int]:
    with session_scope() as s:
        ids = list(s.scalars(select(Contract.id)))
    return {cid: ingest_contract(cid) for cid in ids}


if __name__ == "__main__":
    print(ingest_all_contracts())
