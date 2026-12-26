from app.agents.contract import contract_agent
from app.db.seed import CUSTOMER_PROFILES, contract_terms_for
from app.db.session import session_scope
from app.rag.retriever import retrieve


def test_retrieval_finds_late_payment_clause(seeded_db):
    with session_scope() as s:
        hits = retrieve(s, 3, "late payment charge percent per month", k=3)
    assert hits[0].clause.startswith("5.")
    assert "per month" in hits[0].text


def test_retrieval_is_scoped_to_customer(seeded_db):
    with session_scope() as s:
        hits = retrieve(s, 5, "credit limit", k=20)
    name = CUSTOMER_PROFILES[4][0]
    assert all(h.text for h in hits)
    from app.db.models import ContractChunk
    with session_scope() as s:
        assert {s.get(ContractChunk, h.chunk_id).customer_id for h in hits} == {5}
    assert any(name in h.text for h in retrieve_all(5))


def retrieve_all(cid):
    with session_scope() as s:
        return retrieve(s, cid, "parties agreement customer supplier", k=20)


def test_contract_agent_extracts_terms_with_citations(seeded_db):
    for cid in (1, 4, 12):
        expected = contract_terms_for(cid, CUSTOMER_PROFILES[cid - 1])
        out = contract_agent({"customer_id": cid})["contract"]
        assert out["terms"]["net_days"] == expected["net_days"]
        assert out["terms"]["late_fee_pct"] == expected["late_fee_pct"]
        assert out["terms"]["credit_limit"] == f"{expected['credit_limit']:.3f}"
        assert out["citations"]["late_fee_pct"].startswith("[5. Late Payment")
