"""Evaluation suite.

1. Intent classification (EN + AR) - accuracy, per-intent recall, date & instalment extraction.
2. Draft safety on the seeded portfolio - every outgoing draft must pass amount + tone guardrails.

Runs locally and prints a report. If LANGSMITH_API_KEY is set it also uploads the dataset and
records an experiment in LangSmith (`--langsmith`).

    python -m evals.run_evals
    python -m evals.run_evals --langsmith
"""
from __future__ import annotations

import argparse
import calendar
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from app.agents.intent import classify_reply

DATASET = Path(__file__).with_name("dataset.jsonl")
TODAY = date(2026, 12, 24)


def load() -> list[dict]:
    return [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]


def expected_date(offset) -> str | None:
    if offset is None:
        return None
    if offset == "eom":
        return TODAY.replace(day=calendar.monthrange(TODAY.year, TODAY.month)[1]).isoformat()
    return (TODAY + timedelta(days=int(offset))).isoformat()


def eval_intents() -> dict:
    rows = load()
    correct, per_intent, misses = 0, defaultdict(lambda: [0, 0]), []
    date_ok = date_total = inst_ok = inst_total = 0
    for r in rows:
        pred = classify_reply(r["text"], TODAY)
        hit = pred["intent"] == r["intent"]
        correct += hit
        per_intent[r["intent"]][0] += hit
        per_intent[r["intent"]][1] += 1
        if not hit:
            misses.append({"text": r["text"], "expected": r["intent"], "got": pred["intent"]})
        if "date_offset" in r:
            date_total += 1
            date_ok += pred.get("promised_date") == expected_date(r["date_offset"])
        if "installments" in r:
            inst_total += 1
            inst_ok += pred.get("requested_installments") == r["installments"]
    return {
        "n": len(rows),
        "accuracy": round(correct / len(rows), 3),
        "recall": {k: round(v[0] / v[1], 3) for k, v in per_intent.items()},
        "date_extraction": round(date_ok / date_total, 3) if date_total else None,
        "installment_extraction": round(inst_ok / inst_total, 3) if inst_total else None,
        "misses": misses,
    }


def eval_drafts() -> dict:
    """Draft every customer's reminder and verify it against the guardrails."""
    from app.agents.contract import contract_agent
    from app.agents.guardrails import check_message
    from app.agents.outreach import outreach_agent
    from app.agents.risk import build_queue, risk_agent
    from app.db.seed import seed

    seed()
    results = Counter()
    failures = []
    for row in build_queue():
        state = {"customer_id": row["customer_id"], "as_of": date.today().isoformat(), "mode": "outreach"}
        state |= risk_agent(state)
        state |= contract_agent(state)
        state |= outreach_agent(state)
        d = state["draft"]
        g = check_message(d["body"], allowed_amounts={Decimal(a) for a in d["allowed_amounts"]},
                          language=d["language"], channel=d["channel"])
        results["pass" if g["ok"] else "fail"] += 1
        if not g["ok"]:
            failures.append({"customer_id": row["customer_id"], "violations": g["violations"]})
    total = sum(results.values())
    return {"drafts": total, "guardrail_pass_rate": round(results["pass"] / total, 3) if total else None,
            "failures": failures}


def upload_to_langsmith() -> None:
    from langsmith import Client, evaluate

    client = Client()
    name = "collections-reply-intents"
    if not client.has_dataset(dataset_name=name):
        ds = client.create_dataset(name, description="Customer replies to payment reminders (EN/AR)")
        client.create_examples(dataset_id=ds.id, inputs=[{"text": r["text"]} for r in load()],
                               outputs=[{"intent": r["intent"]} for r in load()])

    def target(inputs: dict) -> dict:
        return {"intent": classify_reply(inputs["text"], TODAY)["intent"]}

    def correct_intent(outputs: dict, reference_outputs: dict) -> bool:
        return outputs["intent"] == reference_outputs["intent"]

    evaluate(target, data=name, evaluators=[correct_intent], experiment_prefix="intent-classifier")
    print("Uploaded experiment to LangSmith dataset:", name)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--langsmith", action="store_true")
    p.add_argument("--skip-drafts", action="store_true")
    args = p.parse_args()
    report = {"intents": eval_intents()}
    if not args.skip_drafts:
        report["drafts"] = eval_drafts()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.langsmith:
        upload_to_langsmith()
