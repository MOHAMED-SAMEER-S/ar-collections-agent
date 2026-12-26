from decimal import Decimal

from app.agents.guardrails import check_message, money_values

ALLOWED = {Decimal("1234.567"), Decimal("409.819")}


def run(body, lang="en", channel="whatsapp", others=None):
    return check_message(body, allowed_amounts=ALLOWED, language=lang, channel=channel, other_customer_names=others)


def test_correct_amounts_pass():
    r = run("Dear Ali, invoice INV-1002 for BHD 1,234.567 and BHD 409.819 is overdue since 2026-10-01.")
    assert r["ok"], r


def test_wrong_amount_is_caught():
    r = run("Please pay BHD 1,234.560 today.")
    assert not r["ok"]
    assert r["violations"][0]["rule"] == "amount_mismatch"


def test_arabic_indic_digits_are_checked():
    assert money_values("المبلغ ١٬٢٣٤٫٥٦٧ دينار") == [Decimal("1234.567")]
    r = run("المبلغ المستحق ٩٩٩٫٠٠٠ دينار بحريني يرجى السداد", lang="ar")
    assert any(v["rule"] == "amount_mismatch" for v in r["violations"])


def test_threatening_tone_blocked_en_and_ar():
    assert any(v["rule"] == "tone" for v in run("Pay now or we call the police.")["violations"])
    assert any(v["rule"] == "tone" for v in run("ادفع وإلا سنبلغ الشرطة فوراً", lang="ar")["violations"])


def test_legal_language_is_flagged_not_blocked():
    r = run("We may need to consider legal action if unpaid.")
    assert r["ok"] and "legal_language" in r["flags"]


def test_other_customer_name_leak():
    r = run("Unlike Seef Facilities Management, you are late.", others=["Seef Facilities Management"])
    assert any(v["rule"] == "data_leakage" for v in r["violations"])


def test_language_mismatch():
    assert any(v["rule"] == "language" for v in run("Dear customer, please pay.", lang="ar")["violations"])


def test_whatsapp_length_limit():
    assert any(v["rule"] == "length" for v in run("a " * 800)["violations"])
    assert run("a " * 800, channel="email")["ok"]


def test_rounded_amounts_and_percentages():
    # an LLM rounding 1,234.567 to 1,234.57 must be caught; percentages must not be treated as money
    assert any(v["rule"] == "amount_mismatch" for v in run("Please pay BHD 1,234.57 now.")["violations"])
    assert any(v["rule"] == "amount_mismatch" for v in run("Please pay BHD 1,235 now.")["violations"])
    assert run("A late charge of 1.5% per month and 10% VAT applies to INV-1002 due 2026-10-01.")["ok"]
