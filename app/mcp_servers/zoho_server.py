"""Zoho Books MCP server.

mock mode: reads/writes the local database (which mirrors Zoho).
live mode: calls the Zoho Books v3 REST API with an OAuth refresh token and upserts the
           results into the local mirror, so the agents always read one consistent store.

Run standalone (streamable HTTP):  python -m app.mcp_servers.zoho_server --http --port 8101
"""
from __future__ import annotations

import argparse
import time
from datetime import date, datetime
from decimal import Decimal

import httpx
from mcp.server.mcpserver import MCPServer
from sqlalchemy import select

from app.config import get_settings
from app.db.models import Customer, Invoice, InvoiceStatus
from app.db.session import session_scope
from app.money import q, vat_split

server = MCPServer("zoho-books", instructions="Accounts receivable data from Zoho Books (invoices, customers, payments).")

_token_cache: dict = {"token": None, "expires": 0.0}


# ----------------------------------------------------------------- live API helpers
def _access_token() -> str:
    s = get_settings()
    if _token_cache["token"] and _token_cache["expires"] > time.time() + 60:
        return _token_cache["token"]
    resp = httpx.post(
        f"{s.zoho_accounts_domain}/oauth/v2/token",
        params={"refresh_token": s.zoho_refresh_token, "client_id": s.zoho_client_id,
                "client_secret": s.zoho_client_secret, "grant_type": "refresh_token"},
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    _token_cache.update(token=data["access_token"], expires=time.time() + int(data.get("expires_in", 3600)))
    return data["access_token"]


def _zoho(method: str, path: str, **kwargs) -> dict:
    s = get_settings()
    params = kwargs.pop("params", {}) | {"organization_id": s.zoho_organization_id}
    resp = httpx.request(method, f"{s.zoho_api_domain}/books/v3{path}", params=params,
                         headers={"Authorization": f"Zoho-oauthtoken {_access_token()}"}, timeout=30, **kwargs)
    resp.raise_for_status()
    return resp.json()


def _live_sync() -> dict:
    """Pull overdue invoices + their contacts from Zoho into the local mirror."""
    created = updated = 0
    page = 1
    with session_scope() as s:
        while True:
            data = _zoho("GET", "/invoices", params={"status": "overdue", "page": page, "per_page": 200})
            for zi in data.get("invoices", []):
                cust = s.scalar(select(Customer).where(Customer.zoho_contact_id == zi["customer_id"]))
                if cust is None:
                    contact = _zoho("GET", f"/contacts/{zi['customer_id']}")["contact"]
                    person = (contact.get("contact_persons") or [{}])[0]
                    cust = Customer(zoho_contact_id=zi["customer_id"], name=contact["contact_name"],
                                    contact_person=f"{person.get('first_name', '')} {person.get('last_name', '')}".strip() or contact["contact_name"],
                                    email=contact.get("email") or person.get("email") or "",
                                    phone=contact.get("mobile") or person.get("mobile") or contact.get("phone") or "",
                                    language=(contact.get("language_code") or "en")[:2],
                                    credit_limit=q(contact.get("credit_limit") or 0))
                    s.add(cust)
                    s.flush()
                inv = s.scalar(select(Invoice).where(Invoice.zoho_invoice_id == zi["invoice_id"]))
                total = q(zi["total"])
                subtotal, vat = vat_split(total)
                values = dict(number=zi["invoice_number"], customer_id=cust.id,
                              issue_date=date.fromisoformat(zi["date"]), due_date=date.fromisoformat(zi["due_date"]),
                              subtotal=subtotal, vat=vat, total=total, balance=q(zi["balance"]),
                              status=InvoiceStatus.overdue)
                if inv is None:
                    s.add(Invoice(zoho_invoice_id=zi["invoice_id"], **values))
                    created += 1
                else:
                    for k, v in values.items():
                        setattr(inv, k, v)
                    updated += 1
            if not data.get("page_context", {}).get("has_more_page"):
                break
            page += 1
    return {"mode": "live", "created": created, "updated": updated}


def _invoice_dict(inv: Invoice, today: date) -> dict:
    return {
        "invoice_id": inv.id, "number": inv.number, "customer_id": inv.customer_id,
        "issue_date": inv.issue_date.isoformat(), "due_date": inv.due_date.isoformat(),
        "subtotal": str(inv.subtotal), "vat": str(inv.vat), "total": str(inv.total), "balance": str(inv.balance),
        "status": inv.status.value, "days_overdue": max(0, (today - inv.due_date).days),
    }


# ----------------------------------------------------------------------- tools
@server.tool()
def sync_overdue_invoices() -> dict:
    """Refresh the local AR mirror from Zoho Books (no-op in mock mode)."""
    if get_settings().zoho_mode == "live":
        return _live_sync()
    return {"mode": "mock", "created": 0, "updated": 0}


@server.tool()
def list_overdue_invoices(as_of: str | None = None) -> dict:
    """List all unpaid invoices that are past their due date."""
    today = date.fromisoformat(as_of) if as_of else date.today()
    with session_scope() as s:
        rows = s.scalars(
            select(Invoice).where(Invoice.status.in_([InvoiceStatus.open, InvoiceStatus.overdue]),
                                  Invoice.due_date < today, Invoice.balance > 0).order_by(Invoice.due_date)
        ).all()
        return {"invoices": [_invoice_dict(i, today) for i in rows]}


@server.tool()
def get_customer_account(customer_id: int, as_of: str | None = None) -> dict:
    """Customer profile, open invoices and payment history (days late on paid invoices)."""
    today = date.fromisoformat(as_of) if as_of else date.today()
    with session_scope() as s:
        c = s.get(Customer, customer_id)
        if c is None:
            return {"error": f"customer {customer_id} not found"}
        open_inv = [_invoice_dict(i, today) for i in c.invoices
                    if i.status in (InvoiceStatus.open, InvoiceStatus.overdue, InvoiceStatus.disputed) and i.balance > 0]
        history = [{"number": i.number, "total": str(i.total), "days_late": max(0, (i.paid_date - i.due_date).days)}
                   for i in c.invoices if i.status == InvoiceStatus.paid and i.paid_date]
        return {
            "customer": {"id": c.id, "name": c.name, "contact_person": c.contact_person, "email": c.email,
                         "phone": c.phone, "language": c.language, "preferred_channel": c.preferred_channel,
                         "credit_limit": str(c.credit_limit), "segment": c.segment,
                         "broken_promises": c.broken_promises, "do_not_contact": c.do_not_contact},
            "open_invoices": open_inv,
            "payment_history": history,
        }


@server.tool()
def add_invoice_comment(invoice_number: str, comment: str) -> dict:
    """Add an internal comment to an invoice (visible to the finance team in Zoho)."""
    with session_scope() as s:
        inv = s.scalar(select(Invoice).where(Invoice.number == invoice_number))
        if inv is None:
            return {"error": f"invoice {invoice_number} not found"}
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        inv.notes = ((inv.notes or "") + f"\n[{stamp}] {comment}").strip()
        if get_settings().zoho_mode == "live" and inv.zoho_invoice_id:
            _zoho("POST", f"/invoices/{inv.zoho_invoice_id}/comments", json={"description": comment})
        return {"ok": True, "invoice": invoice_number}


@server.tool()
def mark_invoice_disputed(invoice_number: str, reason: str) -> dict:
    """Flag an invoice as disputed so automated reminders pause for it."""
    with session_scope() as s:
        inv = s.scalar(select(Invoice).where(Invoice.number == invoice_number))
        if inv is None:
            return {"error": f"invoice {invoice_number} not found"}
        inv.status = InvoiceStatus.disputed
        inv.notes = ((inv.notes or "") + f"\n[dispute] {reason}").strip()
        return {"ok": True}


@server.tool()
def record_payment(invoice_number: str, amount: str, payment_date: str | None = None) -> dict:
    """Record a customer payment against an invoice (mock mode / demo simulation)."""
    with session_scope() as s:
        inv = s.scalar(select(Invoice).where(Invoice.number == invoice_number))
        if inv is None:
            return {"error": f"invoice {invoice_number} not found"}
        if inv.status == InvoiceStatus.paid or inv.balance <= 0:
            return {"error": f"invoice {invoice_number} is already paid"}
        paid = q(Decimal(amount))
        inv.balance = q(max(inv.balance - paid, Decimal("0")))
        if inv.balance == 0:
            inv.status = InvoiceStatus.paid
            inv.paid_date = date.fromisoformat(payment_date) if payment_date else date.today()
        return {"ok": True, "balance": str(inv.balance), "status": inv.status.value}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--http", action="store_true")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8101)
    a = p.parse_args()
    if a.http:
        server.run("streamable-http", host=a.host, port=a.port, stateless_http=True, json_response=True)
    else:
        server.run("stdio")
