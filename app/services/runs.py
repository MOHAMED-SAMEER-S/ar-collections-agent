"""Application services used by the API, the Celery worker and the dashboard."""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from langgraph.types import Command
from sqlalchemy import select

from app.agents.graph import get_graph
from app.agents.risk import build_queue
from app.db.models import Approval, ApprovalStatus, Customer, Message, PaymentPromise
from app.db.session import session_scope
from app.llm.client import configure_tracing
from app.services.audit import audit

configure_tracing()


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": 40,
            "tags": ["collections-agent"], "metadata": {"thread_id": thread_id}}


def _persist_interrupt(thread_id: str, result: dict) -> int | None:
    """When the graph pauses at human_approval, store an Approval row for the inbox."""
    interrupts = result.get("__interrupt__") or []
    if not interrupts:
        return None
    payload = interrupts[0].value
    with session_scope() as s:
        existing = s.scalar(select(Approval).where(Approval.thread_id == thread_id,
                                                   Approval.status == ApprovalStatus.pending))
        if existing:
            return existing.id
        a = Approval(thread_id=thread_id, customer_id=payload["customer_id"], reasons=payload["reasons"],
                     draft_subject=payload["draft"]["subject"], draft_body=payload["draft"]["body"],
                     channel=payload["draft"]["channel"], language=payload["draft"]["language"],
                     amount_at_stake=payload["risk"].get("outstanding") or 0, payload=payload)
        s.add(a)
        s.flush()
        approval_id = a.id
    audit("supervisor", "approval_requested", payload["customer_id"], thread_id, reasons=payload["reasons"])
    return approval_id


def _summarise(thread_id: str, result: dict) -> dict:
    approval_id = _persist_interrupt(thread_id, result)
    return {
        "thread_id": thread_id,
        "customer_id": result.get("customer_id"),
        "outcome": "pending_approval" if approval_id else result.get("outcome", "unknown"),
        "approval_id": approval_id,
        "risk": {k: (result.get("risk") or {}).get(k) for k in ("score", "tier", "stage")},
        "steps": result.get("steps", []),
    }


def run_case(customer_id: int, run_id: str | None = None, as_of: date | None = None) -> dict:
    run_id = run_id or uuid.uuid4().hex[:8]
    thread_id = f"outreach-{customer_id}-{run_id}"
    state = {"run_id": run_id, "thread_id": thread_id, "mode": "outreach", "customer_id": customer_id,
             "as_of": (as_of or date.today()).isoformat(), "steps": []}
    return _summarise(thread_id, get_graph().invoke(state, _config(thread_id)))


def run_collection_cycle(as_of: date | None = None, limit: int | None = None) -> dict:
    """Daily job: rank the portfolio, then run every customer case through the agent graph."""
    run_id = datetime.now(UTC).strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:4]
    queue = build_queue(as_of)
    if limit:
        queue = queue[:limit]
    audit("scheduler", "collection_run_started", run_id=run_id, customers=len(queue))
    results = [run_case(row["customer_id"], run_id, as_of) for row in queue]
    summary: dict[str, int] = {}
    for r in results:
        key = r["outcome"].split(":")[0]
        summary[key] = summary.get(key, 0) + 1
    audit("scheduler", "collection_run_finished", run_id=run_id, summary=summary)
    return {"run_id": run_id, "customers": len(queue), "summary": summary, "results": results}


def _digits(phone: str | None) -> str:
    return "".join(ch for ch in (phone or "") if ch.isdigit())


def find_customer_by_phone(phone: str) -> int | None:
    """Map an inbound WhatsApp sender to a customer.

    In test mode all outbound messages go to WHATSAPP_TEST_RECIPIENT, so a reply from that number
    belongs to whichever customer we last messaged on WhatsApp.
    """
    from app.config import get_settings

    digits = _digits(phone)
    if not digits:
        return None
    test = _digits(get_settings().whatsapp_test_recipient)
    if test and test[-8:] == digits[-8:]:
        with session_scope() as s:
            last = s.scalar(select(Message.customer_id).where(Message.direction == "out", Message.channel == "whatsapp")
                            .order_by(Message.created_at.desc(), Message.id.desc()).limit(1))
        if last:
            return last
    with session_scope() as s:
        for cid, p in s.execute(select(Customer.id, Customer.phone)).all():
            if _digits(p).endswith(digits[-8:]):
                return cid
    return None


def handle_inbound(customer_id: int, text: str, channel: str = "whatsapp", as_of: date | None = None) -> dict:
    """A customer replied: store it and run the reply flow of the agent graph."""
    with session_scope() as s:
        cust = s.get(Customer, customer_id)
        if cust is None:
            raise ValueError(f"customer {customer_id} not found")
        msg = Message(customer_id=customer_id, direction="in", channel=channel, language=cust.language, body=text)
        s.add(msg)
        s.flush()
        msg_id = msg.id
    thread_id = f"reply-{customer_id}-{msg_id}-{uuid.uuid4().hex[:6]}"  # globally unique checkpoint thread
    state = {"run_id": f"in{msg_id}", "thread_id": thread_id, "mode": "reply", "customer_id": customer_id,
             "inbound_text": text, "inbound_message_id": msg_id, "as_of": (as_of or date.today()).isoformat(),
             "steps": []}
    result = get_graph().invoke(state, _config(thread_id))
    if result.get("intent"):
        with session_scope() as s:
            s.get(Message, msg_id).intent = result["intent"]["intent"]
    out = _summarise(thread_id, result)
    out["intent"] = result.get("intent")
    out["plan"] = result.get("plan")
    return out


def decide_approval(approval_id: int, action: str, user: str = "manager", body: str | None = None,
                    note: str | None = None) -> dict:
    """Resume a paused graph with the human decision: approve | edit | reject."""
    if action not in ("approve", "edit", "reject"):
        raise ValueError("action must be approve, edit or reject")
    with session_scope() as s:
        a = s.get(Approval, approval_id)
        if a is None:
            raise ValueError(f"approval {approval_id} not found")
        if a.status != ApprovalStatus.pending:
            raise ValueError(f"approval {approval_id} already {a.status.value}")
        thread_id, customer_id = a.thread_id, a.customer_id
    result = get_graph().invoke(Command(resume={"action": action, "body": body, "user": user, "note": note}),
                                _config(thread_id))
    status = {"approve": ApprovalStatus.approved, "edit": ApprovalStatus.edited, "reject": ApprovalStatus.rejected}[action]
    with session_scope() as s:
        a = s.get(Approval, approval_id)
        a.status, a.decided_by, a.decision_note = status, user, note
        a.decided_at = datetime.now(UTC)
        if body:
            a.draft_body = body
    audit(user, f"approval_{status.value}", customer_id, thread_id, approval_id=approval_id,
          outcome=result.get("outcome"))
    return {"approval_id": approval_id, "status": status.value, "outcome": result.get("outcome"),
            "steps": result.get("steps", [])}


def check_broken_promises(as_of: date | None = None) -> int:
    """Promise date passed and invoice still unpaid -> mark broken, raise customer's risk."""
    today = as_of or date.today()
    n = 0
    with session_scope() as s:
        for p in s.scalars(select(PaymentPromise).where(PaymentPromise.status == "open",
                                                        PaymentPromise.promised_date < today)):
            cust = s.get(Customer, p.customer_id)
            still_owing = any(i.balance > 0 and i.status.value in ("open", "overdue") for i in cust.invoices)
            p.status = "broken" if still_owing else "kept"
            if still_owing:
                cust.broken_promises += 1
                n += 1
    if n:
        audit("scheduler", "promises_broken", count=n)
    return n
