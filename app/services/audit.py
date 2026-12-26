from __future__ import annotations

import json
from decimal import Decimal

from app.db.models import AuditLog
from app.db.session import session_scope


def _jsonable(obj):
    return json.loads(json.dumps(obj, default=lambda o: str(o) if isinstance(o, Decimal) else repr(o)))


def audit(actor: str, action: str, customer_id: int | None = None, thread_id: str | None = None, **details) -> None:
    """Append-only audit trail of every agent decision and human action."""
    with session_scope() as s:
        s.add(AuditLog(actor=actor, action=action, customer_id=customer_id, thread_id=thread_id,
                       details=_jsonable(details)))
