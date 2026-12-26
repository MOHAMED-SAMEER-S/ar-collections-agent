"""Outreach Agent.

outreach mode: drafts the reminder for the customer's escalation stage, language and channel.
reply mode:    understands the customer's reply, proposes a payment plan if asked, drafts the answer.

When an LLM is configured it writes a more natural message from a strict facts sheet; the
guardrail node then verifies every amount. If the LLM draft fails, the template is used.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal

from app.agents import templates
from app.agents.intent import classify_reply, propose_plan
from app.config import get_settings
from app.llm.client import llm_text
from app.money import q

SYSTEM = (
    "You write accounts-receivable messages for a Bahraini B2B supplier. Rules: be polite and professional; "
    "use ONLY the amounts, invoice numbers and dates given in FACTS, formatted exactly as given (BHD with 3 decimals); "
    "never threaten, never mention police, jail, shaming or travel bans; do not mention legal action unless FACTS.stage is 4; "
    "write entirely in {language_name}; for WhatsApp keep it under 900 characters; sign off as the Accounts Team of {company}. "
    "Return only the message text."
)


def _facts(state: dict) -> dict:
    acc, risk = state["account"], state["risk"]
    overdue = [i for i in acc["open_invoices"] if i["number"] in risk.get("overdue_invoices", [])] or acc["open_invoices"]
    terms = state.get("contract", {}).get("terms", {})
    cites = state.get("contract", {}).get("citations", {})
    return {
        "contact": acc["customer"]["contact_person"],
        "invoices": overdue,
        "outstanding": risk.get("outstanding") or str(q(sum(Decimal(i["balance"]) for i in overdue))),
        "late_fee_pct": terms.get("late_fee_pct"),
        "late_fee_cite": cites.get("late_fee_pct", ""),
        "net_days": terms.get("net_days"),
    }


def allowed_amounts(state: dict, plan: dict | None = None) -> set[Decimal]:
    acc = state["account"]
    vals = {q(Decimal(i[k])) for i in acc["open_invoices"] for k in ("balance", "total", "vat", "subtotal")}
    vals.add(q(sum(Decimal(i["balance"]) for i in acc["open_invoices"])))
    if state.get("risk", {}).get("outstanding"):
        vals.add(q(Decimal(state["risk"]["outstanding"])))
    if plan:
        vals.add(q(Decimal(plan["total"])))
        vals |= {q(Decimal(r["amount"])) for r in plan["installments"]}
    return vals


def _maybe_llm(base_text: str, facts: dict, lang: str, channel: str, purpose: str) -> tuple[str, str]:
    s = get_settings()
    system = SYSTEM.format(language_name="Arabic" if lang == "ar" else "English", company=s.company_name)
    user = (f"PURPOSE: {purpose}\nCHANNEL: {channel}\nFACTS: {json.dumps(facts, ensure_ascii=False, default=str)}\n"
            f"REFERENCE DRAFT (improve wording, keep every fact):\n{base_text}")
    text = llm_text(system, user)
    return (text, "llm") if text else (base_text, "template")


def outreach_agent(state: dict) -> dict:
    acc = state["account"]
    cust = acc["customer"]
    lang, channel = cust["language"], cust["preferred_channel"]
    facts = _facts(state)
    today = date.fromisoformat(state["as_of"])

    if state["mode"] == "outreach":
        stage = state["risk"]["stage"]
        base = templates.reminder(stage, lang, facts)
        body, source = _maybe_llm(base, {**facts, "stage": stage}, lang, channel, f"stage {stage} payment reminder")
        draft = {"channel": channel, "language": lang, "subject": templates.SUBJECTS[lang][stage],
                 "body": body, "template_body": base, "source": source, "kind": f"reminder_stage_{stage}",
                 "allowed_amounts": [str(a) for a in allowed_amounts(state)]}
        return {"draft": draft, "intent": None, "plan": None, "steps": [f"outreach:draft:{source}"]}

    # ---- reply mode
    intent = classify_reply(state.get("inbound_text") or "", today)
    plan = None
    ctx = dict(facts)
    if intent["intent"] == "payment_plan":
        n = intent.get("requested_installments") or 3
        start = date.fromisoformat(intent["promised_date"]) if intent.get("promised_date") else today + timedelta(days=7)
        plan = propose_plan(Decimal(facts["outstanding"]), n, start)
        ctx["plan"] = plan
    if intent["intent"] == "will_pay":
        ctx["promised_date"] = intent.get("promised_date") or (today + timedelta(days=7)).isoformat()
        intent["promised_date"] = ctx["promised_date"]
    base = templates.reply(intent["intent"], lang, ctx)
    body, source = _maybe_llm(base, {**facts, "intent": intent, "plan": plan}, lang, channel,
                              f"reply to customer message (intent={intent['intent']})")
    company = get_settings().company_name
    draft = {"channel": channel, "language": lang, "subject": templates.SUBJECTS[lang]["reply"].format(company=company),
             "body": body, "template_body": base, "source": source, "kind": f"reply_{intent['intent']}",
             "allowed_amounts": [str(a) for a in allowed_amounts(state, plan)]}
    return {"draft": draft, "intent": intent, "plan": plan, "steps": [f"outreach:reply:{intent['intent']}:{source}"]}
