"""Odoo Community MCP server (accounting / invoicing).

mock mode: the local demo database is the ERP.
live mode: talks to Odoo 19+ through the JSON-2 external API
           (POST {ODOO_URL}/json/2/<model>/<method>, `Authorization: bearer <API key>`),
           mirrors overdue customer invoices into the local store, and writes notes,
           disputes and payments back to Odoo (chatter + payment wizard).

Odoo setup: install the **Invoicing** app, then Preferences > Account Security > New API Key.
Run standalone:  python -m app.mcp_servers.odoo_server --http --port 8101
"""
from __future__ import annotations

import argparse
import logging
from datetime import date
from decimal import Decimal

import httpx
from mcp.server.mcpserver import MCPServer
from sqlalchemy import select

from app.config import get_settings
from app.db.models import Customer, Invoice, InvoiceStatus
from app.db.session import session_scope
from app.mcp_servers import ledger
from app.money import q

logging.getLogger("httpx").setLevel(logging.WARNING)

server = MCPServer("odoo", instructions="Accounts receivable data from Odoo Community (customer invoices, partners, payments).")

INVOICE_FIELDS = ["name", "partner_id", "invoice_date", "invoice_date_due", "amount_untaxed", "amount_tax",
                  "amount_total", "amount_residual", "payment_state", "state"]
PARTNER_FIELDS = ["name", "email", "phone", "lang", "credit_limit", "child_ids"]


class OdooError(RuntimeError):
    pass


def odoo(model: str, method: str, **params):
    """Call one Odoo model method over JSON-2. All arguments are named (ids, domain, fields, vals_list, …)."""
    s = get_settings()
    headers = {"Authorization": f"bearer {s.odoo_api_key}", "Content-Type": "application/json; charset=utf-8",
               "User-Agent": "ar-collections-agent"}
    if s.odoo_db:
        headers["X-Odoo-Database"] = s.odoo_db
    try:
        r = httpx.post(f"{s.odoo_url.rstrip('/')}/json/2/{model}/{method}", json=params, headers=headers, timeout=30)
    except httpx.HTTPError as exc:
        raise OdooError(f"cannot reach Odoo at {s.odoo_url}: {exc}") from exc
    if r.status_code >= 400:
        try:
            msg = r.json().get("message") or r.text
        except ValueError:
            msg = r.text
        raise OdooError(f"Odoo {model}.{method} → {r.status_code}: {msg[:400]}")
    return r.json()


def _lang(code: str | None) -> str:
    return "ar" if (code or "").startswith("ar") else "en"


def _upsert_customer(s, partner: dict, contacts: dict[int, str]) -> Customer:
    cust = s.scalar(select(Customer).where(Customer.odoo_partner_id == partner["id"]))
    values = dict(name=partner["name"], email=partner.get("email") or "", phone=partner.get("phone") or "",
                  language=_lang(partner.get("lang")), credit_limit=q(partner.get("credit_limit") or 0),
                  contact_person=next((contacts[c] for c in partner.get("child_ids") or [] if c in contacts), partner["name"]))
    if cust is None:
        cust = Customer(odoo_partner_id=partner["id"], preferred_channel="whatsapp" if values["phone"] else "email", **values)
        s.add(cust)
        s.flush()
    else:
        for k, v in values.items():
            setattr(cust, k, v)
    return cust


def live_sync() -> dict:
    """Mirror Odoo's unpaid posted customer invoices (and their partners) into the local store."""
    moves = odoo("account.move", "search_read",
                 domain=[["move_type", "=", "out_invoice"], ["state", "=", "posted"],
                         ["payment_state", "in", ["not_paid", "partial"]]],
                 fields=INVOICE_FIELDS, order="invoice_date_due asc")
    partner_ids = sorted({m["partner_id"][0] for m in moves if m["partner_id"]})
    partners = odoo("res.partner", "read", ids=partner_ids, fields=PARTNER_FIELDS) if partner_ids else []
    child_ids = sorted({c for p in partners for c in p.get("child_ids") or []})
    contacts = {c["id"]: c["name"] for c in odoo("res.partner", "read", ids=child_ids, fields=["name"])} if child_ids else {}
    today = date.today()
    created = updated = 0
    open_ids = {m["id"] for m in moves}
    with session_scope() as s:
        by_partner = {p["id"]: _upsert_customer(s, p, contacts) for p in partners}
        for m in moves:
            cust = by_partner.get(m["partner_id"][0]) if m["partner_id"] else None
            if cust is None or not m["invoice_date_due"]:
                continue
            due = date.fromisoformat(m["invoice_date_due"])
            values = dict(number=m["name"], customer_id=cust.id,
                          issue_date=date.fromisoformat(m["invoice_date"] or m["invoice_date_due"]), due_date=due,
                          subtotal=q(m["amount_untaxed"]), vat=q(m["amount_tax"]), total=q(m["amount_total"]),
                          balance=q(m["amount_residual"]))
            inv = s.scalar(select(Invoice).where(Invoice.odoo_move_id == m["id"]))
            if inv is None:
                s.add(Invoice(odoo_move_id=m["id"], status=InvoiceStatus.overdue if due < today else InvoiceStatus.open,
                              **values))
                created += 1
            else:
                for k, v in values.items():
                    setattr(inv, k, v)
                if inv.status != InvoiceStatus.disputed:
                    inv.status = InvoiceStatus.overdue if due < today else InvoiceStatus.open
                updated += 1
        # invoices that disappeared from the unpaid list were paid in Odoo
        for inv in s.scalars(select(Invoice).where(Invoice.odoo_move_id.is_not(None),
                                                   Invoice.status.in_(list(ledger.OPEN)))):
            if inv.odoo_move_id not in open_ids:
                inv.balance, inv.status = Decimal("0"), InvoiceStatus.paid
                inv.paid_date = inv.paid_date or today
    return {"mode": "live", "created": created, "updated": updated, "unpaid_in_odoo": len(moves)}


def _post_note(inv: Invoice | None, body: str) -> None:
    if inv is not None and inv.odoo_move_id and get_settings().odoo_mode == "live":
        odoo("account.move", "message_post", ids=[inv.odoo_move_id], body=body,
             message_type="comment", subtype_xmlid="mail.mt_note")


def register_payment(move_id: int, amount: str, payment_date: str | None = None) -> int:
    """Use Odoo's own 'Register Payment' wizard so journals and reconciliation stay correct."""
    ctx = {"active_model": "account.move", "active_ids": [move_id]}
    vals = {"amount": float(amount)}
    if payment_date:
        vals["payment_date"] = payment_date
    wizard_ids = odoo("account.payment.register", "create", vals_list=[vals], context=ctx)
    odoo("account.payment.register", "action_create_payments", ids=wizard_ids, context=ctx)
    return wizard_ids[0]


# ----------------------------------------------------------------------- tools
@server.tool()
def sync_overdue_invoices() -> dict:
    """Refresh the local AR mirror from Odoo (no-op in mock mode)."""
    if get_settings().odoo_mode == "live":
        return live_sync()
    return {"mode": "mock", "created": 0, "updated": 0}


@server.tool()
def list_overdue_invoices(as_of: str | None = None) -> dict:
    """List all unpaid invoices that are past their due date."""
    return ledger.list_overdue(as_of)


@server.tool()
def get_customer_account(customer_id: int, as_of: str | None = None) -> dict:
    """Customer profile, open invoices and payment history (days late on paid invoices)."""
    return ledger.customer_account(customer_id, as_of)


@server.tool()
def add_invoice_comment(invoice_number: str, comment: str) -> dict:
    """Add an internal note to the invoice's chatter in Odoo."""
    res, inv = ledger.add_note(invoice_number, comment)
    _post_note(inv, comment)
    return res


@server.tool()
def mark_invoice_disputed(invoice_number: str, reason: str) -> dict:
    """Flag an invoice as disputed (reminders pause) and log the reason in Odoo's chatter."""
    res, inv = ledger.mark_disputed(invoice_number, reason)
    _post_note(inv, f"⚠️ Customer disputes this invoice: {reason}")
    return res


@server.tool()
def record_payment(invoice_number: str, amount: str, payment_date: str | None = None) -> dict:
    """Record a customer payment (in live mode through Odoo's Register Payment wizard)."""
    if get_settings().odoo_mode == "live":
        with session_scope() as s:
            inv = ledger.get_invoice(s, invoice_number)
            move_id = inv.odoo_move_id if inv else None
        if move_id:
            register_payment(move_id, amount, payment_date)
    return ledger.apply_payment(invoice_number, amount, payment_date)[0]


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
