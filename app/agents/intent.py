"""Understanding customer replies (English + Arabic) and building payment plans.

classify_reply() uses the LLM with structured output when available and always runs the
rule-based classifier too; the rules win on high-precision signals (dispute / already paid)
so a hallucinated "will_pay" can never hide a dispute.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.llm.client import llm_structured
from app.money import q

Intent = Literal["will_pay", "payment_plan", "already_paid", "dispute", "other"]

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

KEYWORDS: dict[str, list[str]] = {
    "dispute": ["dispute", "wrong amount", "incorrect", "not received", "never received", "damaged", "never ordered",
                "overcharged", "not ours", "خطأ", "غير صحيح", "لم نستلم", "اعتراض", "تالف", "لم نطلب"],
    "already_paid": ["already paid", "paid it", "paid yesterday", "paid today", "transferred", "sent the payment",
                     "payment done", "made the payment", "دفعنا", "دفعت", "تم الدفع", "تم التحويل", "حولت", "حوّلت", "سددنا"],
    "payment_plan": ["installment", "instalment", "in parts", "split", "partial payment", "payment plan", "monthly payments",
                     "تقسيط", "أقساط", "اقساط", "دفعات", "على دفعات"],
    "will_pay": ["will pay", "we'll pay", "i'll pay", "will transfer", "will settle", "pay by", "next week", "tomorrow",
                 "end of month", "end of the month", "this week", "on sunday", "on monday", "سأدفع", "سوف ندفع", "سندفع",
                 "راح ندفع", "بندفع", "الأسبوع القادم", "الاسبوع الجاي", "بكرة", "غدا", "غداً", "نهاية الشهر", "سنحول"],
}
PRIORITY = ["dispute", "already_paid", "payment_plan", "will_pay"]

WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
            "الاثنين": 0, "الثلاثاء": 1, "الأربعاء": 2, "الخميس": 3, "الجمعة": 4, "السبت": 5, "الأحد": 6}
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m} | {
    m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
ARABIC_NUMBERS = {"شهرين": 2, "ثلاث": 3, "ثلاثة": 3, "اربع": 4, "أربع": 4, "أربعة": 4, "خمس": 5, "ستة": 6}


class ReplyAnalysis(BaseModel):
    intent: Intent
    promised_date: str | None = Field(None, description="ISO date the customer promises to pay, if any")
    requested_installments: int | None = Field(None, description="Number of instalments/months requested")
    summary: str = Field("", description="One-line summary of the reply in English")


def _norm(text: str) -> str:
    return text.translate(ARABIC_DIGITS).lower()


def rule_intent(text: str) -> tuple[str, float]:
    t = _norm(text)
    for intent in PRIORITY:
        if any(k in t for k in KEYWORDS[intent]):
            return intent, 0.9 if intent in ("dispute", "already_paid") else 0.8
    return "other", 0.4


def extract_date(text: str, today: date) -> date | None:
    t = _norm(text)
    if any(k in t for k in ("tomorrow", "بكرة", "غدا", "غداً")):
        return today + timedelta(days=1)
    if any(k in t for k in ("day after tomorrow", "بعد بكرة")):
        return today + timedelta(days=2)
    if any(k in t for k in ("end of month", "end of the month", "نهاية الشهر", "آخر الشهر", "اخر الشهر")):
        return today.replace(day=calendar.monthrange(today.year, today.month)[1])
    if any(k in t for k in ("next week", "الأسبوع القادم", "الاسبوع القادم", "الاسبوع الجاي")):
        return today + timedelta(days=7)
    if any(k in t for k in ("next month", "الشهر القادم", "الشهر الجاي")):
        return today + timedelta(days=30)
    m = re.search(r"in (\d{1,2}) days|خلال (\d{1,2}) (?:يوم|أيام|ايام)", t)
    if m:
        return today + timedelta(days=int(m.group(1) or m.group(2)))
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?\b", t)  # dd/mm(/yyyy) - GCC format
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else today.year
        y = y + 2000 if y < 100 else y
        try:
            cand = date(y, mo, d)
            return cand if cand >= today or m.group(3) else date(y + 1, mo, d)
        except ValueError:
            pass
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3,9})\b|\b([a-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?\b", t)
    if m:
        d, mon = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        if mon in MONTHS:
            try:
                cand = date(today.year, MONTHS[mon], int(d))
                return cand if cand >= today else date(today.year + 1, MONTHS[mon], int(d))
            except ValueError:
                pass
    for name, wd in WEEKDAYS.items():
        if name in t:
            delta = (wd - today.weekday()) % 7 or 7
            return today + timedelta(days=delta)
    return None


def extract_installments(text: str) -> int | None:
    t = _norm(text)
    m = re.search(r"(\d{1,2})\s*(?:months|month|installments|instalments|parts|payments|أشهر|اشهر|شهور|أقساط|اقساط|دفعات)", t)
    if m:
        return int(m.group(1))
    for word, n in ARABIC_NUMBERS.items():
        if word in t:
            return n
    for word, n in {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}.items():
        if re.search(rf"\b{word}\b\s+(?:months|installments|instalments|parts|payments)", t):
            return n
    return None


def classify_reply(text: str, today: date) -> dict:
    intent, conf = rule_intent(text)
    result = {"intent": intent, "confidence": conf, "source": "rules",
              "promised_date": (d.isoformat() if (d := extract_date(text, today)) else None),
              "requested_installments": extract_installments(text), "summary": text[:120]}

    llm = llm_structured(
        ReplyAnalysis,
        f"You classify customer replies to invoice payment reminders. Today is {today.isoformat()}. "
        "Intents: will_pay (promises a date/soon), payment_plan (asks to pay in instalments), "
        "already_paid (says payment was made), dispute (disagrees with invoice/goods), other. "
        "Replies may be in Arabic or English.",
        text,
    )
    if llm is not None:
        result["source"] = "llm+rules"
        if intent not in ("dispute", "already_paid"):  # rules are authoritative on high-risk intents
            result["intent"] = llm.intent
            result["confidence"] = 0.85
        if not result["promised_date"] and llm.promised_date:
            result["promised_date"] = llm.promised_date
        if not result["requested_installments"] and llm.requested_installments:
            result["requested_installments"] = llm.requested_installments
        result["summary"] = llm.summary or result["summary"]
    return result


def propose_plan(total: Decimal, installments: int, start: date) -> dict:
    """Split `total` into monthly instalments; the last one absorbs fils rounding."""
    installments = max(1, installments)
    each = q(total / installments)
    rows = []
    for i in range(installments):
        amount = each if i < installments - 1 else q(total - each * (installments - 1))
        month = start.month - 1 + i
        year = start.year + month // 12
        month = month % 12 + 1
        day = min(start.day, calendar.monthrange(year, month)[1])
        rows.append({"no": i + 1, "amount": str(amount), "due": date(year, month, day).isoformat()})
    return {"total": str(q(total)), "installments": rows, "months": installments}
