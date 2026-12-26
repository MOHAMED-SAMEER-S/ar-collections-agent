from app.agents.risk import score_account, stage_for, tier_for


def account(days=(10,), balance="500.000", credit="6000", history=(), broken=0, dnc=False):
    return {
        "customer": {"credit_limit": credit, "broken_promises": broken, "do_not_contact": dnc},
        "open_invoices": [{"number": f"INV-{i}", "balance": balance, "days_overdue": d, "status": "overdue"}
                          for i, d in enumerate(days)],
        "payment_history": [{"days_late": h} for h in history],
    }


def test_low_risk_good_payer():
    r = score_account(account(days=(5,), history=(0, 2)))
    assert r["tier"] == "low" and r["stage"] == 1 and r["score"] < 30


def test_critical_bad_payer_goes_pre_legal():
    r = score_account(account(days=(130, 60), balance="4000.000", history=(70, 80), broken=3))
    assert r["tier"] == "critical"
    assert r["stage"] == 4
    assert r["score"] >= 75
    assert r["outstanding"] == "8000.000"


def test_score_is_bounded_and_explainable():
    r = score_account(account(days=(400,), balance="999999.000", history=(400,), broken=10))
    assert r["score"] <= 100
    assert set(r["factors"]) == {"days_overdue", "credit_utilisation", "payment_history", "broken_promises"}


def test_skip_when_nothing_overdue_or_do_not_contact():
    assert score_account(account(days=(0,)))["skip"]
    assert score_account(account(days=(30,), dnc=True))["skip_reason"] == "do_not_contact"


def test_disputed_invoices_are_excluded():
    acc = account(days=(50,))
    acc["open_invoices"][0]["status"] = "disputed"
    assert score_account(acc)["skip"]


def test_tiers_and_stages():
    assert [tier_for(x) for x in (10, 30, 55, 75)] == ["low", "medium", "high", "critical"]
    assert stage_for(10, "medium", 0) == 1
    assert stage_for(30, "medium", 0) == 2
    assert stage_for(60, "medium", 0) == 3
    assert stage_for(100, "medium", 0) == 4
    assert stage_for(30, "low", 0) == 1  # good payers get softer tone
    assert stage_for(20, "critical", 2) == 4  # serial promise-breakers escalate
