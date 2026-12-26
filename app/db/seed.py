"""Seed realistic (fictional) data: 20 Bahraini customers, 50 invoices, 20 contract PDFs.

Run:  python -m app.db.seed  [--reset]
All dates are relative to today so the demo always looks current.
"""
from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete, select

from app.config import ROOT_DIR, get_settings
from app.db.models import (
    Approval,
    AuditLog,
    Base,
    Contract,
    ContractChunk,
    Customer,
    Invoice,
    InvoiceStatus,
    KpiSnapshot,
    Message,
    PaymentPromise,
)
from app.db.session import get_engine, init_db, session_scope
from app.money import add_vat, q

# name, contact, language, channel, behaviour, segment
CUSTOMER_PROFILES: list[tuple[str, str, str, str, str, str]] = [
    ("Al Noor Trading Co. W.L.L.", "Ahmed Al Khalifa", "ar", "whatsapp", "slow", "SME"),
    ("Seef Facilities Management", "Sarah Thomas", "en", "email", "good", "Enterprise"),
    ("Muharraq Marine Services", "Yousif Al Doseri", "ar", "whatsapp", "bad", "SME"),
    ("Riffa Medical Centre", "Dr. Priya Nair", "en", "email", "good", "Enterprise"),
    ("Juffair Hospitality Group", "Omar Haddad", "en", "whatsapp", "slow", "Enterprise"),
    ("Sitra Industrial Supplies", "Hassan Al Sayed", "ar", "whatsapp", "bad", "SME"),
    ("Amwaj Interiors", "Leila Mansour", "en", "whatsapp", "new", "SME"),
    ("Hamad Town Bakery", "Fatima Jaffar", "ar", "whatsapp", "slow", "Micro"),
    ("Isa Town Auto Parts", "Ali Abdulla", "ar", "whatsapp", "good", "SME"),
    ("Diplomatic Area Consulting", "James Carter", "en", "email", "slow", "SME"),
    ("Budaiya Farms", "Mariam Al Aali", "ar", "whatsapp", "good", "Micro"),
    ("Zallaq Resorts Supplies", "Rashid Bucheeri", "en", "email", "bad", "Enterprise"),
    ("Hidd Logistics Hub", "Vikram Shah", "en", "whatsapp", "slow", "Enterprise"),
    ("Saar Schools Trust", "Noora Al Mahmood", "ar", "email", "good", "Enterprise"),
    ("Adliya Cafe Collective", "Khalid Fakhro", "en", "whatsapp", "new", "Micro"),
    ("Tubli Water Works", "Abbas Al Mutawa", "ar", "whatsapp", "slow", "SME"),
    ("Galali Electrical Contracting", "Mohammed Rafi", "en", "whatsapp", "bad", "SME"),
    ("Manama Print House", "Huda Al Zayani", "ar", "email", "good", "Micro"),
    ("Askar Cement Products", "Salman Al Ansari", "ar", "whatsapp", "slow", "Enterprise"),
    ("Durrat Events & Exhibitions", "Nadia Kanoo", "en", "email", "bad", "SME"),
]

# behaviour -> (avg days late on paid invoices, overdue days range for open invoices, broken promises)
BEHAVIOUR = {
    "good": (3, (5, 20), 0),
    "slow": (25, (15, 70), 1),
    "bad": (55, (40, 160), 3),
    "new": (0, (8, 35), 0),
}


def contract_terms_for(idx: int, profile: tuple) -> dict:
    rng = random.Random(1000 + idx)
    name, _contact, _lang, _chan, behaviour, segment = profile
    credit = {"Enterprise": 15000, "SME": 6000, "Micro": 2000}[segment]
    return {
        "supplier": get_settings().company_name,
        "name": name,
        "contract_ref": f"GS-SA-{2024 + idx % 2}-{idx:03d}",
        "net_days": rng.choice([30, 30, 45, 60]) if segment == "Enterprise" else rng.choice([15, 30, 30]),
        "late_fee_pct": rng.choice(["1", "1.5", "2"]),
        "credit_limit": Decimal(credit),
        "suspend_after_days": rng.choice([30, 45, 60]),
        "early_discount_pct": rng.choice([None, None, "2"]) if behaviour != "bad" else None,
        "early_discount_days": 10,
        "dispute_window_days": rng.choice([7, 10, 14]),
        "term_years": rng.choice([1, 2, 3]),
    }


def _phone(idx: int) -> str:
    return f"+9733600{idx:04d}"


def reset_db() -> None:
    engine = get_engine()
    Base.metadata.drop_all(engine)
    init_db(engine)


def seed(reset: bool = False, today: date | None = None, ingest: bool = True) -> dict:
    """Create customers, invoices and contracts. Idempotent unless reset=True."""
    from scripts.make_contract_pdfs import CONTRACT_DIR, write_contract_pdf

    today = today or date.today()
    if reset:
        reset_db()
    else:
        init_db()

    with session_scope() as s:
        if s.scalar(select(Customer.id).limit(1)) is not None:
            return {"status": "already-seeded"}

        rng = random.Random(42)
        invoice_no = 1000
        invoices_created = 0
        # 50 invoices across 20 customers: first 10 customers get 3, rest get 2
        for idx, profile in enumerate(CUSTOMER_PROFILES, start=1):
            name, contact, lang, channel, behaviour, segment = profile
            terms = contract_terms_for(idx, profile)
            avg_late, overdue_range, broken = BEHAVIOUR[behaviour]
            cust = Customer(
                zoho_contact_id=f"ZC{460000 + idx}",
                name=name,
                contact_person=contact,
                email=f"accounts{idx:02d}@example.com",
                phone=_phone(idx),
                language=lang,
                preferred_channel=channel,
                credit_limit=terms["credit_limit"],
                segment=segment,
                broken_promises=broken,
            )
            s.add(cust)
            s.flush()

            n_invoices = 3 if idx <= 10 else 2
            for k in range(n_invoices):
                invoice_no += 1
                size = {"Enterprise": (1200, 6500), "SME": (300, 2600), "Micro": (80, 900)}[segment]
                subtotal = q(rng.uniform(*size))
                vat, total = add_vat(subtotal)
                # first invoice of good/new customers is historical & paid; others open
                is_paid = (k == 0 and behaviour in ("good", "slow")) or (k == 0 and idx % 4 == 0)
                if is_paid:
                    issue = today - timedelta(days=rng.randint(100, 160))
                    due = issue + timedelta(days=terms["net_days"])
                    paid = due + timedelta(days=max(0, int(rng.gauss(avg_late, 4))))
                    inv = Invoice(number=f"INV-{invoice_no}", zoho_invoice_id=f"ZI{900000 + invoice_no}",
                                  customer_id=cust.id, issue_date=issue, due_date=due, subtotal=subtotal,
                                  vat=vat, total=total, balance=Decimal("0"), status=InvoiceStatus.paid,
                                  paid_date=paid)
                else:
                    days_over = rng.randint(*overdue_range)
                    if behaviour == "new" and k == n_invoices - 1:
                        days_over = -rng.randint(3, 12)  # not yet due
                    due = today - timedelta(days=days_over)
                    issue = due - timedelta(days=terms["net_days"])
                    partially_paid = behaviour == "slow" and k == 1
                    balance = q(total * Decimal("0.6")) if partially_paid else total
                    status = InvoiceStatus.overdue if days_over > 0 else InvoiceStatus.open
                    inv = Invoice(number=f"INV-{invoice_no}", zoho_invoice_id=f"ZI{900000 + invoice_no}",
                                  customer_id=cust.id, issue_date=issue, due_date=due, subtotal=subtotal,
                                  vat=vat, total=total, balance=balance, status=status)
                s.add(inv)
                invoices_created += 1

            pdf_path = CONTRACT_DIR / f"contract_{idx:02d}.pdf"
            if not pdf_path.exists():
                write_contract_pdf(terms, pdf_path)
            s.add(Contract(customer_id=cust.id, title=f"Supply Agreement {terms['contract_ref']}",
                           file_path=str(pdf_path.relative_to(ROOT_DIR))))

    if ingest:
        from app.rag.ingest import ingest_all_contracts

        ingest_all_contracts()

    from app.services.kpis import compute_kpis

    with session_scope() as s:
        s.add(KpiSnapshot(label="baseline", values=compute_kpis(s, today=today)))

    return {"status": "seeded", "customers": len(CUSTOMER_PROFILES), "invoices": invoices_created}


def clear_activity() -> None:
    """Remove messages/approvals/promises/audit but keep master data (handy for demos)."""
    with session_scope() as s:
        for model in (PaymentPromise, Message, Approval, AuditLog):
            s.execute(delete(model))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="drop and recreate all tables first")
    args = parser.parse_args()
    print(seed(reset=args.reset))
    _ = ContractChunk  # keep import for create_all
