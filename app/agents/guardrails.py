"""Guardrails run on every outgoing message before it can be sent.

1. Amount accuracy  - every money figure in the text must exist in the database facts.
2. Tone             - no threatening / abusive language (EN + AR).
3. Legal language   - allowed only with human approval.
4. Data leakage     - no other customer's name may appear.
5. Language         - Arabic customers get Arabic, English customers get English.
6. Length           - WhatsApp messages stay short enough to read.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from app.money import q

MONEY = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+(?:\.\d{1,3})?|\d+\.\d{1,3})(?![\d%])(?!\s%)")  # money-like, not percentages
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
ARABIC_CHARS = re.compile(r"[\u0600-\u06FF]")

FORBIDDEN = [
    "police", "jail", "prison", "arrest", "threat", "destroy", "shame", "blacklist you", "expose you",
    "consequences for you", "we know where", "stupid", "idiot", "liar", "fraud", "criminal", "travel ban",
    "الشرطة", "سجن", "السجن", "حبس", "تهديد", "فضيحة", "نفضحكم", "حظر سفر", "محتال", "كاذب", "غبي",
]
LEGAL = ["legal action", "lawyer", "court", "lawsuit", "sue ", "litigation", "solicitor",
         "إجراء قانوني", "إجراءات قانونية", "محامي", "المحكمة", "دعوى", "قضائية"]

WHATSAPP_MAX_CHARS = 1200


def money_values(text: str) -> list[Decimal]:
    out = []
    for m in MONEY.findall(text.translate(ARABIC_DIGITS)):
        try:
            out.append(q(Decimal(m.replace(",", ""))))
        except InvalidOperation:
            pass
    return out


def check_message(body: str, *, allowed_amounts: set[Decimal], language: str, channel: str,
                  other_customer_names: list[str] | None = None) -> dict:
    violations: list[dict] = []
    flags: list[str] = []
    lower = body.lower()

    allowed = {q(a) for a in allowed_amounts}
    for amount in money_values(body):
        if amount not in allowed:
            violations.append({"rule": "amount_mismatch", "detail": f"{amount} not in invoice data"})

    for word in FORBIDDEN:
        if word in lower:
            violations.append({"rule": "tone", "detail": f"forbidden phrase: {word!r}"})

    if any(w in lower for w in LEGAL):
        flags.append("legal_language")

    for name in other_customer_names or []:
        if name and name.lower() in lower:
            violations.append({"rule": "data_leakage", "detail": f"mentions another customer: {name}"})

    arabic_ratio = len(ARABIC_CHARS.findall(body)) / max(1, len(re.findall(r"\w", body)))
    if language == "ar" and arabic_ratio < 0.3:
        violations.append({"rule": "language", "detail": "customer prefers Arabic"})
    if language == "en" and arabic_ratio > 0.3:
        violations.append({"rule": "language", "detail": "customer prefers English"})

    if channel == "whatsapp" and len(body) > WHATSAPP_MAX_CHARS:
        violations.append({"rule": "length", "detail": f"{len(body)} chars > {WHATSAPP_MAX_CHARS}"})

    return {"ok": not violations, "violations": violations, "flags": flags}
