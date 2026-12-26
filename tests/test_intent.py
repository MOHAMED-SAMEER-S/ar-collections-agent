from datetime import date
from decimal import Decimal

import pytest

from app.agents.intent import classify_reply, extract_date, extract_installments, propose_plan

TODAY = date(2026, 12, 24)  # a Thursday


@pytest.mark.parametrize("text,intent", [
    ("We will pay next week", "will_pay"),
    ("Sure, will transfer tomorrow", "will_pay"),
    ("Can we pay in 3 instalments?", "payment_plan"),
    ("We already paid this yesterday", "already_paid"),
    ("This invoice is incorrect, we never received the goods", "dispute"),
    ("Who is this?", "other"),
    ("سندفع الأسبوع القادم", "will_pay"),
    ("نطلب تقسيط المبلغ على 3 أشهر", "payment_plan"),
    ("تم التحويل أمس", "already_paid"),
    ("الفاتورة غير صحيحة", "dispute"),
])
def test_rule_classification(text, intent):
    assert classify_reply(text, TODAY)["intent"] == intent


def test_dispute_beats_promise():
    # "will pay" + "wrong amount" must route to a human, not be logged as a promise
    assert classify_reply("We will pay once you fix the wrong amount", TODAY)["intent"] == "dispute"


@pytest.mark.parametrize("text,expected", [
    ("tomorrow", date(2026, 12, 25)),
    ("next week", date(2026, 12, 31)),
    ("end of month", date(2026, 12, 31)),
    ("in 10 days", date(2027, 1, 3)),
    ("on 15/01", date(2027, 1, 15)),
    ("by 2027-02-01", date(2027, 2, 1)),
    ("January 5th", date(2027, 1, 5)),
    ("on Sunday", date(2026, 12, 27)),
    ("بكرة", date(2026, 12, 25)),
    ("نهاية الشهر", date(2026, 12, 31)),
])
def test_date_extraction(text, expected):
    assert extract_date(text, TODAY) == expected


def test_installments():
    assert extract_installments("3 months please") == 3
    assert extract_installments("in two payments") == 2
    assert extract_installments("على ٤ دفعات") == 4
    assert extract_installments("ثلاث دفعات") == 3


def test_plan_sums_exactly_to_the_fils():
    plan = propose_plan(Decimal("1000.000"), 3, date(2027, 1, 31))
    amounts = [Decimal(r["amount"]) for r in plan["installments"]]
    assert sum(amounts) == Decimal("1000.000")
    assert [r["due"] for r in plan["installments"]] == ["2027-01-31", "2027-02-28", "2027-03-31"]
