"""Risk Agent: pulls the customer's AR position via the Zoho MCP server and scores it 0-100.

The score is a transparent weighted model (explainable to a finance manager):
    days overdue (oldest)       40 pts
    credit-limit utilisation    20 pts
    historical lateness         20 pts
    broken promises to pay      20 pts
It also picks the escalation stage (1 friendly -> 4 pre-legal).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.mcp_servers.client import call_tool
from app.money import q

STAGES = {1: "friendly_reminder", 2: "firm_reminder", 3: "final_notice", 4: "pre_legal"}


def tier_for(score: int) -> str:
    if score >= 75:
        return "critical"
    if score >= 55:
        return "high"
    if score >= 30:
        return "medium"
    return "low"


def stage_for(max_days: int, tier: str, broken_promises: int) -> int:
    if max_days > 90:
        stage = 4
    elif max_days > 45:
        stage = 3
    elif max_days > 15:
        stage = 2
    else:
        stage = 1
    if tier == "critical" and broken_promises >= 2:
        stage = max(stage, 4)
    if tier == "low" and stage > 1:
        stage -= 1  # good payers get a softer tone
    return stage


def score_account(account: dict) -> dict:
    cust = account["customer"]
    overdue = [i for i in account["open_invoices"] if i["days_overdue"] > 0 and i["status"] != "disputed"]
    if cust.get("do_not_contact"):
        return {"skip": True, "skip_reason": "do_not_contact", "score": 0, "tier": "low", "stage": 0}
    if not overdue:
        return {"skip": True, "skip_reason": "no_overdue_invoices", "score": 0, "tier": "low", "stage": 0}

    outstanding = q(sum(Decimal(i["balance"]) for i in overdue))
    max_days = max(i["days_overdue"] for i in overdue)
    credit = Decimal(cust["credit_limit"] or 0)
    history = account.get("payment_history", [])
    avg_late = sum(h["days_late"] for h in history) / len(history) if history else None
    broken = int(cust.get("broken_promises", 0))

    f_days = min(max_days / 120, 1) * 40
    f_util = min(float(outstanding / credit), 1) * 20 if credit > 0 else 10
    f_hist = min(avg_late / 60, 1) * 20 if avg_late is not None else 8  # unknown history = mild risk
    f_prom = min(broken, 3) / 3 * 20
    score = int(round(f_days + f_util + f_hist + f_prom))
    tier = tier_for(score)
    stage = stage_for(max_days, tier, broken)
    return {
        "skip": False,
        "score": score,
        "tier": tier,
        "stage": stage,
        "stage_name": STAGES[stage],
        "outstanding": str(outstanding),
        "max_days_overdue": max_days,
        "overdue_invoices": [i["number"] for i in overdue],
        "factors": {
            "days_overdue": round(f_days, 1),
            "credit_utilisation": round(f_util, 1),
            "payment_history": round(f_hist, 1),
            "broken_promises": round(f_prom, 1),
        },
        "avg_days_late_history": round(avg_late, 1) if avg_late is not None else None,
    }


def risk_agent(state: dict) -> dict:
    account = call_tool("zoho", "get_customer_account", {"customer_id": state["customer_id"], "as_of": state["as_of"]})
    if "error" in account:
        return {"account": account, "risk": {"skip": True, "skip_reason": account["error"], "score": 0, "stage": 0},
                "steps": ["risk:error"]}
    risk = score_account(account)
    return {"account": account, "risk": risk, "steps": [f"risk:{risk['score']}/{risk.get('tier')}"]}


def build_queue(as_of: date | None = None) -> list[dict]:
    """Portfolio view: every customer with overdue invoices, highest risk first."""
    as_of_s = (as_of or date.today()).isoformat()
    call_tool("zoho", "sync_overdue_invoices")
    overdue = call_tool("zoho", "list_overdue_invoices", {"as_of": as_of_s})["invoices"]
    queue = []
    for cid in sorted({i["customer_id"] for i in overdue}):
        account = call_tool("zoho", "get_customer_account", {"customer_id": cid, "as_of": as_of_s})
        risk = score_account(account)
        if risk.get("skip"):
            continue
        c = account["customer"]
        queue.append({"customer_id": cid, "customer": c["name"], "language": c["language"],
                      "channel": c["preferred_channel"], **{k: risk[k] for k in
                      ("score", "tier", "stage", "stage_name", "outstanding", "max_days_overdue", "overdue_invoices")}})
    return sorted(queue, key=lambda r: r["score"], reverse=True)
