"""FastAPI service: REST API for the dashboard/integrations + WhatsApp webhook.

Run:  uvicorn app.api.main:app --reload
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agents.risk import build_queue
from app.api.ui import iso
from app.api.ui import router as ui_router
from app.config import ROOT_DIR, get_settings
from app.db.models import Approval, ApprovalStatus, AuditLog, Customer, Message
from app.db.session import init_db, session_scope
from app.services import runs
from app.services.kpis import compute_kpis


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="AI Collections Agent", version="1.0.0", lifespan=lifespan,
              description="Multi-agent accounts-receivable collections (LangGraph + MCP).")
app.include_router(ui_router)
app.mount("/app", StaticFiles(directory=ROOT_DIR / "app" / "web", html=True), name="web")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/app/")


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if x_api_key != get_settings().api_key:
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")


# ------------------------------------------------------------------ schemas
class RunRequest(BaseModel):
    limit: int | None = Field(None, ge=1, description="only process the top-N riskiest customers")
    as_of: date | None = None
    async_: bool = Field(False, alias="async", description="queue on Celery instead of running inline")


class Decision(BaseModel):
    action: str = Field(..., pattern="^(approve|edit|reject)$")
    body: str | None = None
    user: str = "manager"
    note: str | None = None


class InboundMessage(BaseModel):
    customer_id: int
    text: str = Field(..., min_length=1, max_length=4000)
    channel: str = "whatsapp"


# ------------------------------------------------------------------ routes
@app.get("/health")
def health() -> dict:
    s = get_settings()
    return {"status": "ok", "env": s.environment, "erp": s.erp_backend, "erp_mode": s.odoo_mode if s.erp_backend == "odoo" else s.zoho_mode, "whatsapp": s.whatsapp_mode,
            "email": s.email_mode, "mcp_transport": s.mcp_transport,
            "llm": bool(s.groq_api_key or s.google_api_key)}


@app.get("/queue")
def queue(as_of: date | None = None) -> list[dict]:
    return build_queue(as_of)


@app.get("/kpis")
def kpis() -> dict:
    with session_scope() as s:
        return compute_kpis(s)


@app.post("/runs/collection", dependencies=[Depends(require_api_key)])
def start_run(req: RunRequest) -> dict:
    if req.async_:
        from app.worker.tasks import run_collection_cycle_task

        job = run_collection_cycle_task.delay(limit=req.limit, as_of=req.as_of.isoformat() if req.as_of else None)
        return {"queued": True, "task_id": job.id}
    return runs.run_collection_cycle(as_of=req.as_of, limit=req.limit)


@app.post("/runs/customer/{customer_id}", dependencies=[Depends(require_api_key)])
def run_one(customer_id: int) -> dict:
    return runs.run_case(customer_id)


@app.get("/approvals")
def list_approvals(status: ApprovalStatus = ApprovalStatus.pending) -> list[dict]:
    with session_scope() as s:
        rows = s.scalars(select(Approval).where(Approval.status == status).order_by(Approval.created_at)).all()
        return [{"id": a.id, "customer_id": a.customer_id, "customer": a.payload.get("customer"),
                 "reasons": a.reasons, "channel": a.channel, "language": a.language, "subject": a.draft_subject,
                 "body": a.draft_body, "amount_at_stake": str(a.amount_at_stake), "plan": a.payload.get("plan"),
                 "risk": a.payload.get("risk"), "intent": a.payload.get("intent"),
                 "created_at": iso(a.created_at)} for a in rows]


@app.post("/approvals/{approval_id}/decision", dependencies=[Depends(require_api_key)])
def decide(approval_id: int, d: Decision) -> dict:
    try:
        return runs.decide_approval(approval_id, d.action, d.user, d.body, d.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/customers/{customer_id}/conversation")
def conversation(customer_id: int) -> dict:
    with session_scope() as s:
        c = s.get(Customer, customer_id)
        if c is None:
            raise HTTPException(404, "customer not found")
        msgs = s.scalars(select(Message).where(Message.customer_id == customer_id).order_by(Message.created_at)).all()
        return {"customer": c.name, "language": c.language,
                "messages": [{"direction": m.direction, "channel": m.channel, "body": m.body, "intent": m.intent,
                              "auto_sent": m.auto_sent, "at": iso(m.created_at)} for m in msgs]}


@app.get("/audit")
def audit_log(limit: int = Query(100, le=1000)) -> list[dict]:
    with session_scope() as s:
        rows = s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()
        return [{"at": iso(r.created_at), "actor": r.actor, "action": r.action,
                 "customer_id": r.customer_id, "details": r.details} for r in rows]


@app.post("/simulate/inbound", dependencies=[Depends(require_api_key)])
def simulate_inbound(m: InboundMessage) -> dict:
    """Pretend a customer replied (for demos without a real WhatsApp number)."""
    try:
        return runs.handle_inbound(m.customer_id, m.text, m.channel)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


# ------------------------------------------------------------- WhatsApp webhook
@app.get("/webhooks/whatsapp", response_class=PlainTextResponse)
def whatsapp_verify(mode: str = Query(alias="hub.mode"), token: str = Query(alias="hub.verify_token"),
                    challenge: str = Query(alias="hub.challenge")) -> str:
    if mode == "subscribe" and token == get_settings().whatsapp_verify_token:
        return challenge
    raise HTTPException(403, "verification failed")


@app.post("/webhooks/whatsapp")
async def whatsapp_inbound(request: Request, background: BackgroundTasks) -> dict:
    """Meta posts inbound messages here. We ack fast and process in the background."""
    payload = await request.json()
    received = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []) or []:
                if msg.get("type") != "text":
                    continue
                cid = runs.find_customer_by_phone(msg["from"])
                if cid:
                    background.add_task(runs.handle_inbound, cid, msg["text"]["body"], "whatsapp")
                    received += 1
    return {"received": received}
