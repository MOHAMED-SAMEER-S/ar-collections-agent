"""Customer-scoped contract retrieval.

On Postgres the ranking is done in the database with pgvector's cosine distance (<=>).
On SQLite it is done in Python. Results are always filtered to one customer so one
customer's contract can never leak into another customer's message.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Float, bindparam, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import ContractChunk
from app.rag.embeddings import cosine, embed_query


@dataclass
class Hit:
    chunk_id: int
    clause: str
    page: int
    text: str
    score: float

    def citation(self) -> str:
        return f"[{self.clause}, p.{self.page}]"


def retrieve(session: Session, customer_id: int, query: str, k: int | None = None) -> list[Hit]:
    k = k or get_settings().rag_top_k
    qvec = embed_query(query)
    if session.get_bind().dialect.name == "postgresql":
        from pgvector.sqlalchemy import Vector

        qparam = bindparam("qvec", qvec, type_=Vector(len(qvec)))
        dist = ContractChunk.embedding.op("<=>", return_type=Float)(qparam)  # pgvector cosine distance
        rows = session.execute(
            select(ContractChunk, dist.label("d")).where(ContractChunk.customer_id == customer_id).order_by(dist).limit(k)
        ).all()
        return [Hit(c.id, c.clause, c.page, c.text, 1 - float(d)) for c, d in rows]

    chunks = session.scalars(select(ContractChunk).where(ContractChunk.customer_id == customer_id)).all()
    scored = sorted(((cosine(qvec, c.embedding), c) for c in chunks), key=lambda x: x[0], reverse=True)[:k]
    return [Hit(c.id, c.clause, c.page, c.text, float(sc)) for sc, c in scored]
