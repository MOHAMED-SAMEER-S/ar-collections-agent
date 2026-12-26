"""Collections KPIs shown on the dashboard and README."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Approval, ApprovalStatus, AuditLog, Invoice, InvoiceStatus, Message, PaymentPromise


def _f(x) -> float:
    return float(x or 0)


def compute_kpis(session: Session, today: date | None = None, window_days: int = 120) -> dict:
    today = today or date.today()
    open_statuses = (InvoiceStatus.open, InvoiceStatus.overdue, InvoiceStatus.disputed)

    ar_balance = session.scalar(select(func.sum(Invoice.balance)).where(Invoice.status.in_(open_statuses))) or Decimal(0)
    overdue_q = select(func.sum(Invoice.balance), func.count()).where(
        Invoice.status.in_(open_statuses), Invoice.due_date < today, Invoice.balance > 0
    )
    overdue_amount, overdue_count = session.execute(overdue_q).one()
    sales_window = session.scalar(
        select(func.sum(Invoice.total)).where(Invoice.issue_date >= today - timedelta(days=window_days))
    ) or Decimal(0)
    # DSO = AR balance / credit sales in window * days in window
    dso = round(_f(ar_balance) / _f(sales_window) * window_days, 1) if sales_window else None

    # weighted average days overdue
    rows = session.execute(
        select(Invoice.balance, Invoice.due_date).where(Invoice.status.in_(open_statuses), Invoice.due_date < today)
    ).all()
    total_bal = sum(_f(b) for b, _ in rows)
    avg_days_overdue = round(sum(_f(b) * (today - d).days for b, d in rows) / total_bal, 1) if total_bal else 0.0

    out_msgs = session.scalar(select(func.count()).select_from(Message).where(Message.direction == "out")) or 0
    auto_msgs = session.scalar(
        select(func.count()).select_from(Message).where(Message.direction == "out", Message.auto_sent.is_(True))
    ) or 0
    in_msgs = session.scalar(select(func.count()).select_from(Message).where(Message.direction == "in")) or 0
    contacted = session.scalar(
        select(func.count(func.distinct(Message.customer_id))).where(Message.direction == "out")
    ) or 0
    replied = session.scalar(
        select(func.count(func.distinct(Message.customer_id))).where(Message.direction == "in")
    ) or 0

    approvals = dict(
        session.execute(select(Approval.status, func.count()).group_by(Approval.status)).all()
    )
    promises_count, promises_amount = session.execute(
        select(func.count(), func.sum(PaymentPromise.amount))
    ).one()
    collected = session.scalar(
        select(func.sum(Invoice.total)).where(Invoice.status == InvoiceStatus.paid,
                                              Invoice.paid_date >= today - timedelta(days=30))
    ) or Decimal(0)
    guardrail_blocks = session.scalar(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == "guardrail_violation")
    ) or 0

    return {
        "as_of": today.isoformat(),
        "ar_balance": _f(ar_balance),
        "overdue_amount": _f(overdue_amount),
        "overdue_invoices": int(overdue_count or 0),
        "dso_days": dso,
        "avg_days_overdue": avg_days_overdue,
        "messages_sent": int(out_msgs),
        "auto_sent_pct": round(100 * auto_msgs / out_msgs, 1) if out_msgs else 0.0,
        "replies_received": int(in_msgs),
        "response_rate_pct": round(100 * replied / contacted, 1) if contacted else 0.0,
        "approvals_pending": int(approvals.get(ApprovalStatus.pending, 0)),
        "approvals_decided": int(sum(v for k, v in approvals.items() if k != ApprovalStatus.pending)),
        "promises_to_pay": int(promises_count or 0),
        "promised_amount": _f(promises_amount),
        "collected_last_30d": _f(collected),
        "guardrail_blocks": int(guardrail_blocks),
    }
