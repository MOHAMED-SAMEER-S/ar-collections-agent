"""Zoho Books MCP server.

mock mode: reads/writes the local database (which mirrors Zoho).
live mode: calls the Zoho Books v3 REST API with an OAuth refresh token and upserts the
           results into the local mirror, so the agents always read one consistent store.

Run standalone (streamable HTTP):  python -m app.mcp_servers.zoho_server --http --port 8101
"""
from __future__ import annotations

import argparse
import time
from datetime import date

import httpx
from mcp.server.mcpserver import MCPServer
from sqlalchemy import select

from app.config import get_settings
from app.db.models import Customer, Invoice, InvoiceStatus
from app.db.session import session_scope
from app.mcp_servers import ledger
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
    return ledger.list_overdue(as_of)


@server.tool()
def get_customer_account(customer_id: int, as_of: str | None = None) -> dict:
    """Customer profile, open invoices and payment history (days late on paid invoices)."""
    return ledger.customer_account(customer_id, as_of)


@server.tool()
def add_invoice_comment(invoice_number: str, comment: str) -> dict:
    """Add an internal comment to an invoice (visible to the finance team in Zoho)."""
    res, inv = ledger.add_note(invoice_number, comment)
    if inv is not None and get_settings().zoho_mode == "live" and inv.zoho_invoice_id:
        _zoho("POST", f"/invoices/{inv.zoho_invoice_id}/comments", json={"description": comment})
    return res


@server.tool()
def mark_invoice_disputed(invoice_number: str, reason: str) -> dict:
    """Flag an invoice as disputed so automated reminders pause for it."""
    res, inv = ledger.mark_disputed(invoice_number, reason)
    if inv is not None and get_settings().zoho_mode == "live" and inv.zoho_invoice_id:
        _zoho("POST", f"/invoices/{inv.zoho_invoice_id}/comments", json={"description": f"[Dispute] {reason}"})
    return res


@server.tool()
def record_payment(invoice_number: str, amount: str, payment_date: str | None = None) -> dict:
    """Record a customer payment against an invoice (mock mode / demo simulation)."""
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
