"""Local accounts-receivable mirror shared by every ERP MCP server (Odoo, Zoho).

The agents always read this one store. Each ERP server's `sync_overdue_invoices` pulls the
ERP's data into it (live mode) and its write tools push notes/payments back to the ERP.
In mock mode the local demo data *is* the ERP.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select

from app.db.models import Customer, Invoice, InvoiceStatus
from app.db.session import session_scope
from app.money import q

OPEN = (InvoiceStatus.open, InvoiceStatus.overdue, InvoiceStatus.disputed)


def as_of_date(as_of: str | None) -> date:
    return date.fromisoformat(as_of) if as_of else date.today()


def invoice_dict(inv: Invoice, today: date) -> dict:
    return {
        "invoice_id": inv.id, "number": inv.number, "customer_id": inv.customer_id,
        "issue_date": inv.issue_date.isoformat(), "due_date": inv.due_date.isoformat(),
        "subtotal": str(inv.subtotal), "vat": str(inv.vat), "total": str(inv.total), "balance": str(inv.balance),
        "status": inv.status.value, "days_overdue": max(0, (today - inv.due_date).days),
    }


def list_overdue(as_of: str | None = None) -> dict:
    today = as_of_date(as_of)
    with session_scope() as s:
        rows = s.scalars(
            select(Invoice).where(Invoice.status.in_([InvoiceStatus.open, InvoiceStatus.overdue]),
                                  Invoice.due_date < today, Invoice.balance > 0).order_by(Invoice.due_date)
        ).all()
        return {"invoices": [invoice_dict(i, today) for i in rows]}


def customer_account(customer_id: int, as_of: str | None = None) -> dict:
    today = as_of_date(as_of)
    with session_scope() as s:
        c = s.get(Customer, customer_id)
        if c is None:
            return {"error": f"customer {customer_id} not found"}
        open_inv = [invoice_dict(i, today) for i in c.invoices if i.status in OPEN and i.balance > 0]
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


def get_invoice(s, invoice_number: str) -> Invoice | None:
    return s.scalar(select(Invoice).where(Invoice.number == invoice_number))


def add_note(invoice_number: str, comment: str) -> tuple[dict, Invoice | None]:
    with session_scope() as s:
        inv = get_invoice(s, invoice_number)
        if inv is None:
            return {"error": f"invoice {invoice_number} not found"}, None
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        inv.notes = ((inv.notes or "") + f"\n[{stamp}] {comment}").strip()
        return {"ok": True, "invoice": invoice_number}, inv


def mark_disputed(invoice_number: str, reason: str) -> tuple[dict, Invoice | None]:
    with session_scope() as s:
        inv = get_invoice(s, invoice_number)
        if inv is None:
            return {"error": f"invoice {invoice_number} not found"}, None
        inv.status = InvoiceStatus.disputed
        inv.notes = ((inv.notes or "") + f"\n[dispute] {reason}").strip()
        return {"ok": True}, inv


def apply_payment(invoice_number: str, amount: str, payment_date: str | None = None) -> tuple[dict, Invoice | None]:
    with session_scope() as s:
        inv = get_invoice(s, invoice_number)
        if inv is None:
            return {"error": f"invoice {invoice_number} not found"}, None
        if inv.status == InvoiceStatus.paid or inv.balance <= 0:
            return {"error": f"invoice {invoice_number} is already paid"}, None
        paid = q(Decimal(amount))
        inv.balance = q(max(inv.balance - paid, Decimal("0")))
        if inv.balance == 0:
            inv.status = InvoiceStatus.paid
            inv.paid_date = date.fromisoformat(payment_date) if payment_date else date.today()
        return {"ok": True, "balance": str(inv.balance), "status": inv.status.value}, inv
