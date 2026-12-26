"""Generate one sample supply contract PDF per customer (fictional data).

Each contract has different payment terms, late fees, credit limits and discount
clauses, so the Contract Agent's RAG answers differ per customer.
Run:  python -m scripts.make_contract_pdfs
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

from app.config import ROOT_DIR

CONTRACT_DIR = ROOT_DIR / "data" / "contracts"


def contract_clauses(c: dict) -> list[tuple[str, str]]:
    discount = (
        f"The Customer may deduct an early payment discount of {c['early_discount_pct']}% "
        f"if the invoice is settled in full within {c['early_discount_days']} days of the invoice date."
        if c.get("early_discount_pct")
        else "No early payment discount applies under this Agreement."
    )
    return [
        ("1. Parties", f"This Supply Agreement is made between {c['supplier']} (the Supplier) and "
                       f"{c['name']} (the Customer), a company registered in the Kingdom of Bahrain."),
        ("2. Scope", "The Supplier shall deliver office, industrial and facility supplies as ordered "
                     "by the Customer through written purchase orders."),
        ("3. Payment Terms", f"All invoices are payable within {c['net_days']} days of the invoice date "
                             f"(Net {c['net_days']}). Payment shall be made by bank transfer in Bahraini Dinars (BHD)."),
        ("4. Value Added Tax", "All prices are exclusive of VAT. VAT at the prevailing Bahrain rate "
                               "(currently 10%) shall be added to every invoice in accordance with the NBR VAT law."),
        ("5. Late Payment", f"Any amount not paid by the due date shall attract a late payment charge of "
                            f"{c['late_fee_pct']}% per month on the overdue balance, calculated from the due date "
                            f"until the date of payment."),
        ("6. Credit Limit", f"The Supplier grants the Customer a credit limit of BHD {c['credit_limit']:,.3f}. "
                            f"The Supplier may suspend deliveries if the outstanding balance exceeds the credit limit "
                            f"or any invoice is more than {c['suspend_after_days']} days overdue."),
        ("7. Early Payment Discount", discount),
        ("8. Disputes on Invoices", f"The Customer must notify the Supplier in writing of any disputed invoice "
                                    f"within {c['dispute_window_days']} days of receipt. Undisputed portions remain payable "
                                    f"on the due date."),
        ("9. Payment Plans", "The Supplier may, at its sole discretion and in writing, agree to an instalment plan "
                             "for overdue balances. Instalment plans exceeding three months require approval by the "
                             "Supplier's Finance Manager."),
        ("10. Governing Law", "This Agreement is governed by the laws of the Kingdom of Bahrain. Disputes shall first be "
                              "referred to amicable settlement and thereafter to the competent courts of Bahrain."),
        ("11. Term", f"This Agreement is valid for {c['term_years']} year(s) from the effective date and renews "
                     f"automatically unless terminated with 60 days written notice."),
    ]


def write_contract_pdf(customer: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=A4, title=f"Supply Agreement - {customer['name']}")
    story = [Paragraph(f"SUPPLY AGREEMENT - {customer['name']}", styles["Title"]),
             Paragraph(f"Contract ref: {customer['contract_ref']}", styles["Normal"]), Spacer(1, 12)]
    clauses = contract_clauses(customer)
    for i, (heading, body) in enumerate(clauses):
        story += [Paragraph(heading, styles["Heading3"]), Paragraph(body, styles["BodyText"]), Spacer(1, 6)]
        if i == 5:  # put clauses 7+ on page 2 so citations show page numbers
            story.append(PageBreak())
    doc.build(story)
    return path


if __name__ == "__main__":
    from app.db.seed import CUSTOMER_PROFILES, contract_terms_for

    for idx, prof in enumerate(CUSTOMER_PROFILES, start=1):
        terms = contract_terms_for(idx, prof)
        out = write_contract_pdf(terms, CONTRACT_DIR / f"contract_{idx:02d}.pdf")
        print("wrote", out)
