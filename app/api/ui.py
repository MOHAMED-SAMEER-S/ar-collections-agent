"""Endpoints that feed the web dashboard (app/web). Read endpoints are open; writes need X-API-Key."""
from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.agents.risk import build_queue
from app.config import get_settings
from app.db.models import AuditLog, Customer, KpiSnapshot, Message, PaymentPromise
from app.db.session import session_scope
from app.mcp_servers.client import call_tool
from app.services.kpis import compute_kpis

router = APIRouter(prefix="/api/ui", tags=["dashboard"])


def iso(dt: datetime) -> str:
    """ISO-8601 with an explicit UTC offset (SQLite returns naive datetimes stored in UTC)."""
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).isoformat()


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if x_api_key != get_settings().api_key:
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")


def _erp() -> tuple[str, str]:
    s = get_settings()
    return ("Odoo", s.odoo_mode) if s.erp_backend == "odoo" else ("Zoho Books", s.zoho_mode)


@router.get("/config")
def config() -> dict:
    s = get_settings()
    erp_name, erp_mode = _erp()
    llm = "Groq" if s.groq_api_key else ("Gemini" if s.google_api_key else None)
    return {
        "company": s.company_name, "currency": s.currency, "environment": s.environment,
        "integrations": [
            {"name": erp_name, "mode": erp_mode},
            {"name": "WhatsApp", "mode": s.whatsapp_mode,
             "note": "test recipient" if s.whatsapp_mode == "live" and s.whatsapp_test_recipient else None},
            {"name": "Email", "mode": s.email_mode,
             "note": "test recipient" if s.email_mode == "live" and s.email_test_recipient else None},
            {"name": "LLM", "mode": "live" if llm else "rules", "note": llm},
        ],
        # local development convenience: the dashboard unlocks itself. In prod the user types the key.
        "dev_api_key": s.api_key if s.environment == "dev" else None,
    }


def _ageing(overdue: list[dict]) -> list[dict]:
    buckets = {"1–30": 0.0, "31–60": 0.0, "61–90": 0.0, "90+": 0.0}
    counts = dict.fromkeys(buckets, 0)
    for i in overdue:
        d = i["days_overdue"]
        key = "1–30" if d <= 30 else "31–60" if d <= 60 else "61–90" if d <= 90 else "90+"
        buckets[key] += float(i["balance"])
        counts[key] += 1
    return [{"bucket": k, "amount": round(v, 3), "count": counts[k]} for k, v in buckets.items()]


@router.get("/overview")
def overview() -> dict:
    overdue = call_tool("erp", "list_overdue_invoices")["invoices"]
    queue = build_queue()
    with session_scope() as s:
        k = compute_kpis(s)
        base = s.scalar(select(KpiSnapshot).where(KpiSnapshot.label == "baseline").order_by(KpiSnapshot.id))
        promises = s.execute(select(PaymentPromise, Customer.name).join(Customer, Customer.id == PaymentPromise.customer_id)
                             .order_by(PaymentPromise.promised_date).limit(6)).all()
        activity = s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(14)).all()
        names = dict(s.execute(select(Customer.id, Customer.name)).all())
        replied = s.scalar(select(func.count(func.distinct(Message.customer_id))).where(Message.direction == "in")) or 0
        contacted = s.scalar(select(func.count(func.distinct(Message.customer_id))).where(Message.direction == "out")) or 0
        return {
            "kpis": k,
            "baseline": base.values if base else {},
            "ageing": _ageing(overdue),
            "tiers": dict(Counter(r["tier"] for r in queue)),
            "funnel": [
                {"label": "In queue", "value": len(queue)},
                {"label": "Contacted", "value": contacted},
                {"label": "Replied", "value": replied},
                {"label": "Promised", "value": k["promises_to_pay"]},
            ],
            "promises": [{"customer": n, "amount": str(p.amount), "date": p.promised_date.isoformat(), "status": p.status,
                          "installment": f"{p.installment_no}/{p.installments_total}"} for p, n in promises],
            "activity": [{"at": iso(a.created_at), "actor": a.actor, "action": a.action,
                          "customer": names.get(a.customer_id), "details": a.details} for a in activity],
        }


@router.get("/customers")
def customers() -> list[dict]:
    risk = {r["customer_id"]: r for r in build_queue()}
    with session_scope() as s:
        last = {}
        for m in s.scalars(select(Message).order_by(Message.created_at)):
            last[m.customer_id] = m
        out = []
        for c in s.scalars(select(Customer).order_by(Customer.name)):
            m = last.get(c.id)
            r = risk.get(c.id, {})
            out.append({"id": c.id, "name": c.name, "contact": c.contact_person, "language": c.language,
                        "channel": c.preferred_channel, "score": r.get("score"), "tier": r.get("tier"),
                        "outstanding": r.get("outstanding"),
                        "last": {"body": m.body[:140], "direction": m.direction, "at": iso(m.created_at),
                                 "intent": m.intent} if m else None})
        # most recent conversation first, then riskiest
        out.sort(key=lambda x: (x["last"] is None, -datetime.fromisoformat(x["last"]["at"]).timestamp() if x["last"] else 0,
                                -(x["score"] or 0)))
        return out


@router.get("/customers/{customer_id}")
def customer_detail(customer_id: int) -> dict:
    acct = call_tool("erp", "get_customer_account", {"customer_id": customer_id})
    if "error" in acct:
        raise HTTPException(404, acct["error"])
    risk = next((r for r in build_queue() if r["customer_id"] == customer_id), None)
    with session_scope() as s:
        msgs = s.scalars(select(Message).where(Message.customer_id == customer_id).order_by(Message.created_at)).all()
        return {**acct, "risk": risk,
                "messages": [{"id": m.id, "direction": m.direction, "channel": m.channel, "language": m.language,
                              "subject": m.subject, "body": m.body, "intent": m.intent, "auto_sent": m.auto_sent,
                              "at": iso(m.created_at)} for m in msgs]}


class PaymentIn(BaseModel):
    invoice_number: str


@router.post("/customers/{customer_id}/payments", dependencies=[Depends(require_api_key)])
def record_payment(customer_id: int, p: PaymentIn) -> dict:
    acct = call_tool("erp", "get_customer_account", {"customer_id": customer_id})
    inv = next((i for i in acct.get("open_invoices", []) if i["number"] == p.invoice_number), None)
    if inv is None:
        raise HTTPException(404, "open invoice not found for this customer")
    res = call_tool("erp", "record_payment", {"invoice_number": p.invoice_number, "amount": inv["balance"]})
    if "error" in res:
        raise HTTPException(400, res["error"])
    return res
