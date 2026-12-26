"""Bilingual (English / Arabic) message templates.

These are the deterministic fallback when no LLM is available AND the auto-fix target when an
LLM draft fails the guardrails. Amounts are always injected from the database, never typed.
"""
from __future__ import annotations

import re

from app.config import get_settings
from app.money import fmt

SUBJECTS = {
    "en": {1: "Friendly reminder: invoice payment due", 2: "Reminder: overdue invoices",
           3: "Final reminder: overdue invoices", 4: "Urgent: overdue account referred for review",
           "reply": "Re: your account with {company}"},
    "ar": {1: "تذكير ودي بسداد الفاتورة", 2: "تذكير: فواتير متأخرة السداد",
           3: "تذكير نهائي: فواتير متأخرة السداد", 4: "عاجل: إحالة الحساب المتأخر للمراجعة",
           "reply": "رد: حسابكم لدى {company}"},
}


def _clause_no(citation: str) -> str:
    """'[5. Late Payment, p.1]' -> '5'"""
    m = re.match(r"\[(\d+)\.", citation or "")
    return m.group(1) if m else "5"


def invoice_lines(invoices: list[dict], lang: str) -> str:
    if lang == "ar":
        return "\n".join(f"• {i['number']}: {fmt(i['balance'])} (متأخرة {i['days_overdue']} يوماً)" for i in invoices)
    return "\n".join(f"• {i['number']}: {fmt(i['balance'])} ({i['days_overdue']} days overdue)" for i in invoices)


def reminder(stage: int, lang: str, ctx: dict) -> str:
    s = get_settings()
    lines = invoice_lines(ctx["invoices"], lang)
    total = fmt(ctx["outstanding"])
    late = ctx.get("late_fee_pct")
    late_clause = _clause_no(ctx.get("late_fee_cite", ""))
    if lang == "ar":
        opening = f"السيد/السيدة {ctx['contact']} المحترم،\nتحية طيبة من {s.company_name.rstrip('.')}."
        body = {
            1: f"نود تذكيركم بلطف بأن الفواتير التالية مستحقة السداد:\n{lines}\nالإجمالي المستحق: {total} (شامل ضريبة القيمة المضافة 10%).\nإذا كنتم قد سددتم المبلغ فيرجى تجاهل هذه الرسالة.",
            2: f"نلاحظ أن الفواتير التالية لا تزال غير مسددة:\n{lines}\nالإجمالي المستحق: {total}.\nنرجو التكرم بالسداد خلال 7 أيام أو الرد علينا بموعد السداد المتوقع.",
            3: f"هذا تذكير نهائي بخصوص الفواتير التالية:\n{lines}\nالإجمالي المستحق: {total}.\n"
               + (f"وفقاً لبند التأخير في السداد في اتفاقيتكم (البند {late_clause})، تُطبق رسوم تأخير بنسبة {late}% شهرياً.\n" if late else "")
               + "نرجو السداد في أقرب وقت أو التواصل معنا للاتفاق على خطة سداد.",
            4: f"رغم تذكيراتنا السابقة، لا تزال الفواتير التالية غير مسددة:\n{lines}\nالإجمالي المستحق: {total}.\n"
               "تمت إحالة الحساب إلى المدير المالي للمراجعة. نرجو التواصل معنا خلال 5 أيام عمل لتسوية الحساب بشكل ودي.",
        }[stage]
        closing = f"طريقة الدفع: {s.company_iban_note}.\nمع خالص الشكر،\nقسم الحسابات - {s.company_name}"
    else:
        opening = f"Dear {ctx['contact']},\nGreetings from {s.company_name.rstrip('.')}."
        body = {
            1: f"This is a friendly reminder that the following invoice(s) are now due:\n{lines}\nTotal outstanding: {total} (incl. 10% VAT).\nIf you have already paid, please ignore this message.",
            2: f"Our records show the following invoice(s) remain unpaid:\n{lines}\nTotal outstanding: {total}.\nPlease arrange payment within 7 days, or reply with your expected payment date.",
            3: f"This is a final reminder regarding the following invoice(s):\n{lines}\nTotal outstanding: {total}.\n"
               + (f"As per the late payment clause of your agreement (clause {late_clause}), a late charge of {late}% per month applies.\n" if late else "")
               + "Please settle at the earliest, or contact us to agree a payment plan.",
            4: f"Despite our previous reminders, the following invoice(s) remain unpaid:\n{lines}\nTotal outstanding: {total}.\n"
               "Your account has been referred to our Finance Manager for review. Please contact us within 5 working days so we can resolve this amicably.",
        }[stage]
        closing = f"Payment: {s.company_iban_note}.\nKind regards,\nAccounts Team - {s.company_name}"
    return f"{opening}\n\n{body}\n\n{closing}"


def reply(intent: str, lang: str, ctx: dict) -> str:
    s = get_settings()
    contact = ctx["contact"]
    plan_lines = ""
    if ctx.get("plan"):
        if lang == "ar":
            plan_lines = "\n".join(f"• القسط {r['no']}: {fmt(r['amount'])} بتاريخ {r['due']}" for r in ctx["plan"]["installments"])
        else:
            plan_lines = "\n".join(f"• Instalment {r['no']}: {fmt(r['amount'])} on {r['due']}" for r in ctx["plan"]["installments"])
    total = fmt(ctx["outstanding"])
    date_s = ctx.get("promised_date") or ""
    if lang == "ar":
        texts = {
            "will_pay": f"شكراً {contact}. سجلنا التزامكم بسداد مبلغ {total} بتاريخ {date_s}. سنرسل لكم تأكيداً عند استلام الدفعة.",
            "payment_plan": f"شكراً {contact} على تواصلكم. نقترح خطة السداد التالية لإجمالي {total}:\n{plan_lines}\nيرجى تأكيد موافقتكم بالرد على هذه الرسالة.",
            "already_paid": f"شكراً {contact}! يرجى تزويدنا بمرجع التحويل أو إيصال الدفع لنتمكن من مطابقته، وسيؤكد فريقنا المالي الاستلام.",
            "dispute": f"نأسف لسماع ذلك يا {contact}. تم إيقاف التذكيرات على الفاتورة مؤقتاً، وسيتواصل معكم فريق الحسابات خلال يوم عمل واحد.",
            "other": f"شكراً {contact} على رسالتكم. سيتواصل معكم أحد أعضاء فريق الحسابات قريباً.",
        }
        sign = f"\nقسم الحسابات - {s.company_name}"
    else:
        texts = {
            "will_pay": f"Thank you {contact}. We have noted your commitment to pay {total} by {date_s}. We will send a confirmation once the payment is received.",
            "payment_plan": f"Thank you {contact} for reaching out. We can propose the following plan for the total of {total}:\n{plan_lines}\nPlease reply to confirm you agree.",
            "already_paid": f"Thank you {contact}! Could you please share the transfer reference or receipt so we can match it? Our finance team will confirm receipt.",
            "dispute": f"We are sorry to hear that, {contact}. We have paused reminders on this invoice and our accounts team will contact you within 1 business day.",
            "other": f"Thank you for your message, {contact}. A member of our accounts team will get back to you shortly.",
        }
        sign = f"\nAccounts Team - {s.company_name}"
    return texts[intent] + sign
