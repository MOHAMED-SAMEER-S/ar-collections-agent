from __future__ import annotations

from datetime import date

from app.worker.celery_app import celery


@celery.task(bind=True, autoretry_for=(ConnectionError,), retry_backoff=True, max_retries=3)
def run_collection_cycle_task(self, limit: int | None = None, as_of: str | None = None) -> dict:
    from app.services.runs import run_collection_cycle

    res = run_collection_cycle(as_of=date.fromisoformat(as_of) if as_of else None, limit=limit)
    return {"run_id": res["run_id"], "summary": res["summary"]}


@celery.task
def process_inbound_task(customer_id: int, text: str, channel: str = "whatsapp") -> dict:
    from app.services.runs import handle_inbound

    res = handle_inbound(customer_id, text, channel)
    return {"outcome": res["outcome"], "intent": (res.get("intent") or {}).get("intent")}


@celery.task
def check_broken_promises_task() -> int:
    from app.services.runs import check_broken_promises

    return check_broken_promises()
