from __future__ import annotations

import operator
from typing import Annotated, Literal, TypedDict


class CaseState(TypedDict, total=False):
    """Shared state for one customer 'case' flowing through the agent graph."""

    # identity
    run_id: str
    thread_id: str
    mode: Literal["outreach", "reply"]
    as_of: str  # ISO date the run is evaluated at
    customer_id: int
    inbound_text: str | None
    inbound_message_id: int | None

    # agent outputs
    account: dict          # Risk agent  <- zoho MCP
    risk: dict             # Risk agent
    contract: dict         # Contract agent (RAG)
    intent: dict | None    # Outreach agent (reply mode)
    plan: dict | None      # Outreach agent (payment plan proposal)
    draft: dict            # Outreach agent
    guardrails: dict | None
    approval_reasons: list[str]
    approval: dict | None  # human decision from interrupt()
    outcome: str           # sent | skipped | rejected | blocked
    sent: dict

    # bookkeeping
    steps: Annotated[list[str], operator.add]
    next: str
