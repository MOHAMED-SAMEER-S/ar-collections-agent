"""Supervisor Agent: routes the case between agents and enforces the approval policy.

Routing is deterministic (an auditable state machine) - the LLM is used inside agents for
language tasks, never to decide whether money-related actions need a human.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.config import get_settings
from app.db.models import Message
from app.db.session import session_scope


def approval_reasons(state: dict) -> list[str]:
    s = get_settings()
    reasons: list[str] = []
    risk, plan, intent = state.get("risk", {}), state.get("plan"), state.get("intent") or {}
    guard = state.get("guardrails") or {}

    if state.get("mode") == "outreach" and risk.get("stage") == 4:
        reasons.append("Stage 4 pre-legal notice")
    outstanding = Decimal(risk.get("outstanding") or "0")
    if state.get("mode") == "outreach" and outstanding > s.high_value_threshold:
        reasons.append(f"High value: outstanding {outstanding} > {s.high_value_threshold} BHD")
    if plan:
        if Decimal(plan["total"]) > s.plan_approval_threshold:
            reasons.append(f"Payment plan total {plan['total']} > {s.plan_approval_threshold} BHD")
        if len(plan["installments"]) > s.max_auto_installments:
            reasons.append(f"Plan has {len(plan['installments'])} instalments > {s.max_auto_installments}")
    if intent.get("intent") == "dispute":
        reasons.append("Customer disputes the invoice")
    if "legal_language" in guard.get("flags", []) and risk.get("stage") != 4:
        reasons.append("Draft contains legal language")
    if guard.get("autofixed"):
        reasons.append("LLM draft failed guardrails and was replaced by template")
    return reasons


def contacted_recently(customer_id: int, days: int) -> bool:
    cutoff = datetime.now(UTC) - timedelta(days=days)
    with session_scope() as s:
        last = s.scalar(select(Message.created_at).where(Message.customer_id == customer_id, Message.direction == "out")
                        .order_by(Message.created_at.desc()).limit(1))
    if last is None:
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=UTC)
    return last > cutoff


def supervisor(state: dict) -> dict:
    """Decide the next node. Returns {'next': <node or 'end'>} plus any outcome."""
    def go(node: str, **extra):
        return {"next": node, "steps": [f"supervisor->{node}"], **extra}

    if "account" not in state:
        return go("risk")
    risk = state["risk"]
    if risk.get("skip") and state["mode"] == "outreach":
        return go("end", outcome=f"skipped:{risk.get('skip_reason')}")
    if state["mode"] == "outreach" and contacted_recently(state["customer_id"], get_settings().min_days_between_contacts):
        return go("end", outcome="skipped:contacted_recently")
    if "contract" not in state:
        return go("contract")
    if "draft" not in state:
        return go("outreach")
    guard = state.get("guardrails")
    if guard is None:
        return go("guardrails")
    approval = state.get("approval")
    if approval:
        if approval.get("action") == "reject":
            return go("end", outcome="rejected")
        if not guard["ok"]:
            return go("end", outcome="blocked:edited_message_failed_guardrails")
        return go("dispatch")
    if not guard["ok"]:
        return go("human_approval", approval_reasons=approval_reasons(state) + ["Guardrail violations need a human"])
    reasons = approval_reasons(state)
    if reasons:
        return go("human_approval", approval_reasons=reasons)
    return go("dispatch", approval_reasons=[])
