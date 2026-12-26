"""The LangGraph multi-agent graph.

            ┌────────────── supervisor ◄──────────────┐
            │   (routes + approval policy)             │
   risk ◄───┤──► contract ──► outreach ──► guardrails ─┤
            │                                          │
            └──► human_approval (interrupt) ──► dispatch ──► END

Every node returns to the supervisor, which decides the next hop. State is checkpointed
(SQLite locally, Postgres in production) so a run paused for approval survives restarts.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy import select

from app.agents.contract import contract_agent
from app.agents.guardrails import check_message
from app.agents.outreach import outreach_agent
from app.agents.risk import risk_agent
from app.agents.state import CaseState
from app.agents.supervisor import supervisor
from app.config import get_settings
from app.db.models import Customer, Message, PaymentPromise
from app.db.session import session_scope
from app.mcp_servers.client import call_tool
from app.services.audit import audit


# ----------------------------------------------------------------- guardrails node
def _other_customer_names(customer_id: int) -> list[str]:
    with session_scope() as s:
        return list(s.scalars(select(Customer.name).where(Customer.id != customer_id)))


def guardrails_node(state: CaseState) -> dict:
    draft = dict(state["draft"])
    allowed = {Decimal(a) for a in draft["allowed_amounts"]}
    others = _other_customer_names(state["customer_id"])
    kwargs = dict(allowed_amounts=allowed, language=draft["language"], channel=draft["channel"],
                  other_customer_names=others)
    result = check_message(draft["body"], **kwargs)
    autofixed = False
    if not result["ok"]:
        audit("guardrails", "guardrail_violation", state["customer_id"], state.get("thread_id"),
              violations=result["violations"], source=draft.get("source"))
        # auto-fix: an LLM draft that fails falls back to the verified template (only before human review)
        if draft.get("source") == "llm" and not state.get("approval"):
            fixed = check_message(draft["template_body"], **kwargs)
            if fixed["ok"]:
                draft["body"], draft["source"] = draft["template_body"], "template(autofix)"
                result, autofixed = fixed, True
    result["autofixed"] = autofixed
    tag = "ok" if result["ok"] else "fail"
    return {"guardrails": result, "draft": draft, "steps": [f"guardrails:{tag}{'(autofix)' if autofixed else ''}"]}


# ------------------------------------------------------------ human approval node
def human_approval(state: CaseState) -> dict:
    """Pause the graph. The API/dashboard resumes it with Command(resume={...})."""
    acc = state["account"]["customer"]
    decision = interrupt({
        "customer_id": state["customer_id"],
        "customer": acc["name"],
        "reasons": state.get("approval_reasons", []),
        "draft": {k: state["draft"][k] for k in ("channel", "language", "subject", "body", "kind")},
        "risk": {k: state["risk"].get(k) for k in ("score", "tier", "stage", "outstanding")},
        "intent": state.get("intent"),
        "plan": state.get("plan"),
        "guardrails": state.get("guardrails"),
    })
    decision = decision or {}
    update: dict = {"approval": decision, "steps": [f"human:{decision.get('action')}"]}
    if decision.get("action") == "edit" and decision.get("body"):
        draft = dict(state["draft"])
        draft["body"], draft["source"] = decision["body"], "human_edit"
        update["draft"] = draft
        update["guardrails"] = None  # re-check the human's edit
    return update


# ------------------------------------------------------------------ dispatch node
def dispatch(state: CaseState) -> dict:
    draft, cust = state["draft"], state["account"]["customer"]
    if draft["channel"] == "email":
        res = call_tool("email", "send_email", {"to": cust["email"], "subject": draft["subject"],
                                                "body": draft["body"], "rtl": draft["language"] == "ar"})
    else:
        res = call_tool("whatsapp", "send_text", {"to": cust["phone"], "body": draft["body"]})
    if not res.get("ok"):
        audit("dispatch", "send_failed", state["customer_id"], state.get("thread_id"), error=res.get("error"))
        return {"outcome": "send_failed", "sent": res, "steps": ["dispatch:failed"]}

    auto = not state.get("approval")
    intent = (state.get("intent") or {}).get("intent")
    with session_scope() as s:
        msg = Message(customer_id=state["customer_id"], direction="out", channel=draft["channel"],
                      language=draft["language"], subject=draft["subject"], body=draft["body"],
                      intent=intent, escalation_stage=state["risk"].get("stage"), auto_sent=auto,
                      provider_message_id=res.get("message_id"), run_id=state.get("run_id"))
        s.add(msg)
        s.flush()
        msg_id = msg.id
        # record promises to pay
        if intent == "will_pay" and state["intent"].get("promised_date"):
            s.add(PaymentPromise(customer_id=state["customer_id"], amount=Decimal(state["risk"]["outstanding"] or "0"),
                                 promised_date=date.fromisoformat(state["intent"]["promised_date"]),
                                 source_message_id=state.get("inbound_message_id")))
        if intent == "payment_plan" and state.get("plan"):
            rows = state["plan"]["installments"]
            for r in rows:
                s.add(PaymentPromise(customer_id=state["customer_id"], amount=Decimal(r["amount"]),
                                     promised_date=date.fromisoformat(r["due"]), installment_no=r["no"],
                                     installments_total=len(rows), source_message_id=state.get("inbound_message_id")))

    # write back to Zoho so the finance team sees the activity on each invoice
    note = f"Collections agent: sent {draft['kind']} via {draft['channel']} ({'auto' if auto else 'approved'})"
    for inv in state["risk"].get("overdue_invoices", [])[:5]:
        call_tool("zoho", "add_invoice_comment", {"invoice_number": inv, "comment": note})
        if intent == "dispute":
            call_tool("zoho", "mark_invoice_disputed", {"invoice_number": inv,
                                                        "reason": (state.get("inbound_text") or "")[:200]})
    audit("dispatch", "message_sent", state["customer_id"], state.get("thread_id"), message_id=msg_id,
          channel=draft["channel"], kind=draft["kind"], auto=auto, source=draft.get("source"))
    return {"outcome": "sent", "sent": {**res, "message_db_id": msg_id}, "steps": ["dispatch:sent"]}


# ---------------------------------------------------------------- graph assembly
def _route(state: CaseState) -> str:
    nxt = state.get("next", "end")
    return END if nxt == "end" else nxt


def build_graph(checkpointer=None):
    g = StateGraph(CaseState)
    g.add_node("supervisor", supervisor)
    g.add_node("risk", risk_agent)
    g.add_node("contract", contract_agent)
    g.add_node("outreach", outreach_agent)
    g.add_node("guardrails", guardrails_node)
    g.add_node("human_approval", human_approval)
    g.add_node("dispatch", dispatch)

    g.add_edge(START, "supervisor")
    g.add_conditional_edges("supervisor", _route,
                            ["risk", "contract", "outreach", "guardrails", "human_approval", "dispatch", END])
    for node in ("risk", "contract", "outreach", "guardrails", "human_approval"):
        g.add_edge(node, "supervisor")
    g.add_edge("dispatch", END)
    return g.compile(checkpointer=checkpointer)


@lru_cache
def get_checkpointer():
    s = get_settings()
    if s.database_url.startswith("postgresql"):
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg import Connection
        from psycopg.rows import dict_row

        conn = Connection.connect(s.database_url.replace("+psycopg", ""), autocommit=True, prepare_threshold=0,
                                  row_factory=dict_row)
        saver = PostgresSaver(conn)
        saver.setup()
        return saver
    from langgraph.checkpoint.sqlite import SqliteSaver

    Path(s.checkpoint_db_path).parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(s.checkpoint_db_path, check_same_thread=False))


@lru_cache
def get_graph():
    return build_graph(get_checkpointer())


def mermaid() -> str:
    return build_graph().get_graph().draw_mermaid()


