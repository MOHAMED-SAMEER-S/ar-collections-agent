"""Push the demo customers and invoices into a real Odoo database (one time).

    python -m app.db.seed --reset          # local demo data first
    python -m scripts.odoo_seed            # then copy it into Odoo (needs ODOO_URL + ODOO_API_KEY)

Creates (or reuses) a 10% sale tax, one partner per customer (+ contact person), and posted customer
invoices with the same dates and amounts. Paid and partially paid invoices get real payments through
Odoo's Register Payment wizard. Odoo ids are written back to the local rows so later syncs match.
Safe to re-run: records that already have an Odoo id are skipped.
"""
from __future__ import annotations

import sys

from sqlalchemy import select

from app.config import get_settings
from app.db.models import Customer
from app.db.session import session_scope
from app.mcp_servers.odoo_server import OdooError, odoo, register_payment


def ensure_tax_group(name: str) -> int:
    found = odoo("account.tax.group", "search_read", domain=[["name", "=", name]], fields=["name"], limit=1)
    return found[0]["id"] if found else odoo("account.tax.group", "create", vals_list=[{"name": name}])[0]


def ensure_tax() -> int:
    """A 10% sale tax in its own 'VAT 10%' group, so invoice totals read 'VAT 10%' (Bahrain standard rate)."""
    s = get_settings()
    group_id = ensure_tax_group(s.odoo_vat_tax_name)
    found = odoo("account.tax", "search_read", domain=[["type_tax_use", "=", "sale"], ["amount", "=", 10],
                                                        ["amount_type", "=", "percent"]], fields=["name"], limit=1)
    if found:
        odoo("account.tax", "write", ids=[found[0]["id"]], vals={"tax_group_id": group_id})
        return found[0]["id"]
    return odoo("account.tax", "create", vals_list=[{"name": s.odoo_vat_tax_name, "amount": 10, "amount_type": "percent",
                                                      "type_tax_use": "sale", "description": "VAT 10%",
                                                      "tax_group_id": group_id}])[0]


def arabic_lang() -> str | None:
    langs = odoo("res.lang", "search_read", domain=[["code", "=like", "ar%"]], fields=["code"], limit=1)
    return langs[0]["code"] if langs else None


def main() -> int:
    if not get_settings().odoo_api_key:
        print("Set ODOO_URL and ODOO_API_KEY in .env first (see docs/ODOO.md).")
        return 1
    tax_id = ensure_tax()
    ar = arabic_lang()
    made_p = made_i = paid = 0
    with session_scope() as s:
        customers = s.scalars(select(Customer).order_by(Customer.id)).all()
        for c in customers:
            if c.odoo_partner_id is None:
                vals = {"name": c.name, "is_company": True, "email": c.email, "phone": c.phone,
                        "credit_limit": float(c.credit_limit), "customer_rank": 1,
                        "child_ids": [[0, 0, {"name": c.contact_person, "type": "contact", "email": c.email}]]}
                if c.language == "ar" and ar:
                    vals["lang"] = ar
                c.odoo_partner_id = odoo("res.partner", "create", vals_list=[vals])[0]
                made_p += 1
            for inv in sorted(c.invoices, key=lambda i: i.issue_date):
                if inv.odoo_move_id is not None:
                    continue
                move_id = odoo("account.move", "create", vals_list=[{
                    "move_type": "out_invoice", "partner_id": c.odoo_partner_id, "ref": inv.number,
                    "invoice_date": inv.issue_date.isoformat(), "invoice_date_due": inv.due_date.isoformat(),
                    "invoice_line_ids": [[0, 0, {"name": f"Supplies as per order ({inv.number})", "quantity": 1,
                                                 "price_unit": float(inv.subtotal), "tax_ids": [[6, 0, [tax_id]]]}]],
                }])[0]
                odoo("account.move", "action_post", ids=[move_id])
                inv.odoo_move_id = move_id
                made_i += 1
                already_paid = inv.total - inv.balance
                if already_paid > 0:
                    pay_date = (inv.paid_date or inv.due_date).isoformat()
                    register_payment(move_id, str(already_paid), pay_date)
                    paid += 1
                # keep the local number in sync with Odoo's sequence (e.g. INV/2026/00007)
                inv.number = odoo("account.move", "read", ids=[move_id], fields=["name"])[0]["name"]
            s.flush()
    print(f"Odoo seeded: {made_p} partners, {made_i} invoices, {paid} payments registered (tax id {tax_id}).")
    print("Now set ODOO_MODE=live and run a collection cycle; the agents will read from Odoo.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OdooError as exc:
        print(f"❌ {exc}")
        sys.exit(1)
