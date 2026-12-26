"""End-to-end tests of the LangGraph flow (mock integrations, no LLM)."""
import json

from sqlalchemy import select

from app.db.models import Approval, ApprovalStatus, Invoice, InvoiceStatus, Message, PaymentPromise
from app.db.session import session_scope
from app.services import runs


def test_collection_cycle_sends_and_escalates(fresh_db):
    res = runs.run_collection_cycle()
    assert res["customers"] >= 15
    assert res["summary"].get("sent", 0) > 0
    assert res["summary"].get("pending_approval", 0) > 0
    for r in res["results"]:
        if r["risk"]["stage"] == 4:
            assert r["outcome"] == "pending_approval", "pre-legal notices must never auto-send"
    with session_scope() as s:
        msgs = s.scalars(select(Message).where(Message.direction == "out")).all()
        assert msgs and all(m.auto_sent for m in msgs)
        arabic = [m for m in msgs if m.language == "ar"]
        assert arabic and all(any("\u0600" <= ch <= "\u06ff" for ch in m.body) for m in arabic)


def test_graph_path_visits_every_agent(fresh_db):
    r = runs.run_case(18)
    path = [s for s in r["steps"] if not s.startswith("supervisor")]
    assert [p.split(":")[0] for p in path] == ["risk", "contract", "outreach", "guardrails", "dispatch"]


def test_approve_resumes_and_sends(fresh_db):
    r = runs.run_case(3)  # critical customer -> stage 4
    assert r["outcome"] == "pending_approval"
    out = runs.decide_approval(r["approval_id"], "approve", "tester")
    assert out["outcome"] == "sent"
    with session_scope() as s:
        a = s.get(Approval, r["approval_id"])
        assert a.status == ApprovalStatus.approved
        m = s.scalars(select(Message).where(Message.customer_id == 3, Message.direction == "out")).one()
        assert not m.auto_sent
        assert "Collections agent" in s.scalar(select(Invoice.notes).where(Invoice.customer_id == 3,
                                                                           Invoice.notes.is_not(None)).limit(1))


def test_human_edit_is_rechecked_by_guardrails(fresh_db):
    r = runs.run_case(3)
    out = runs.decide_approval(r["approval_id"], "edit", "tester", body="مرحبا، يرجى دفع ٩٩٩٫٠٠٠ دينار فوراً")
    assert out["outcome"].startswith("blocked")


def test_reject_sends_nothing(fresh_db):
    r = runs.run_case(3)
    assert runs.decide_approval(r["approval_id"], "reject", "tester")["outcome"] == "rejected"
    with session_scope() as s:
        assert s.scalar(select(Message).where(Message.customer_id == 3, Message.direction == "out")) is None


def test_reply_promise_is_recorded(fresh_db):
    r = runs.handle_inbound(7, "We will pay next week, sorry")
    assert r["intent"]["intent"] == "will_pay" and r["outcome"] == "sent"
    with session_scope() as s:
        assert s.scalar(select(PaymentPromise).where(PaymentPromise.customer_id == 7)) is not None


def test_arabic_payment_plan_needs_approval_then_creates_instalments(fresh_db):
    r = runs.handle_inbound(1, "نطلب تقسيط المبلغ على 3 أشهر")
    assert r["intent"]["intent"] == "payment_plan"
    assert len(r["plan"]["installments"]) == 3
    assert r["outcome"] == "pending_approval"  # plan total > 2000 BHD
    runs.decide_approval(r["approval_id"], "approve", "tester")
    with session_scope() as s:
        assert len(s.scalars(select(PaymentPromise).where(PaymentPromise.customer_id == 1)).all()) == 3


def test_dispute_goes_to_human_and_pauses_invoice(fresh_db):
    r = runs.handle_inbound(11, "The invoice is incorrect, we never received the goods")
    assert r["outcome"] == "pending_approval"
    runs.decide_approval(r["approval_id"], "approve", "tester")
    with session_scope() as s:
        statuses = {i.status for i in s.scalars(select(Invoice).where(Invoice.customer_id == 11))}
    assert InvoiceStatus.disputed in statuses


def test_bad_llm_draft_is_autofixed(fresh_db, monkeypatch):
    import app.agents.outreach as outreach

    monkeypatch.setattr(outreach, "llm_text", lambda system, user: "Dear Sir, pay BHD 12,345.678 now or else.")
    r = runs.run_case(18)
    assert r["outcome"] == "pending_approval"  # autofixed drafts go to a human
    with session_scope() as s:
        a = s.get(Approval, r["approval_id"])
        assert "12,345.678" not in a.draft_body
        assert any("guardrails" in reason for reason in a.reasons)


def test_broken_promises(fresh_db):
    from datetime import date, timedelta

    runs.handle_inbound(7, "will pay tomorrow")
    assert runs.check_broken_promises(as_of=date.today() + timedelta(days=5)) == 1


def test_outbox_written(fresh_db):
    from app.mcp_servers.whatsapp_server import OUTBOX

    runs.run_case(18)
    last = json.loads(OUTBOX.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert last["id"].startswith(("mock-wa-", "<"))
