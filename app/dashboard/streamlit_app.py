"""Streamlit operations dashboard.

Run:  streamlit run app/dashboard/streamlit_app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # allow `streamlit run` from repo root

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.agents.risk import build_queue  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db.models import (  # noqa: E402
    Approval,
    ApprovalStatus,
    AuditLog,
    Customer,
    KpiSnapshot,
    Message,
    PaymentPromise,
)
from app.db.seed import seed  # noqa: E402
from app.db.session import init_db, session_scope  # noqa: E402
from app.mcp_servers.client import call_tool  # noqa: E402
from app.money import fmt  # noqa: E402
from app.services import runs  # noqa: E402
from app.services.kpis import compute_kpis  # noqa: E402

st.set_page_config(page_title="AI Collections Agent", page_icon="💰", layout="wide")
init_db()
settings = get_settings()

st.markdown("""
<style>
/* Brand palette: Forest Green #2D493B · Cream #F3EADB · Coral #FF7F50 */
:root {--forest:#2D493B; --cream:#F3EADB; --coral:#FF7F50; --ink:#1F3329;}
.rtl {direction: rtl; text-align: right; font-family: 'Noto Naskh Arabic', Tahoma, sans-serif;}
.msg {border-radius: 12px; padding: 10px 14px; margin: 6px 0; white-space: pre-wrap; font-size: 0.92rem; color: var(--ink);}
.out {background: rgba(45, 73, 59, .09); border-left: 4px solid var(--forest);}
.in {background: rgba(255, 127, 80, .13); border-left: 4px solid var(--coral);}
.reason {display:inline-block; background: rgba(255,127,80,.16); color:#A8401C; border:1px solid rgba(255,127,80,.45);
         border-radius: 999px; padding: 2px 10px; margin: 2px 4px 2px 0; font-size: .8rem; font-weight: 600;}
[data-testid="stMetric"] {background: #FBF6EE; border: 1px solid #E2D6C1; border-radius: 12px; padding: 12px 14px;}
[data-testid="stMetricValue"] {color: var(--forest); font-weight: 700;}
[data-testid="stSidebar"] button[kind="primary"] p {color: var(--ink); font-weight: 700;}
[data-testid="stSidebar"] code {background: rgba(243,234,219,.14); color: var(--cream);}
.stTabs [aria-selected="true"] p {color: var(--forest); font-weight: 700;}
h1, h2, h3 {color: var(--forest);}
</style>""", unsafe_allow_html=True)


def bubble(text: str, lang: str, kind: str) -> None:
    cls = f"msg {kind} {'rtl' if lang == 'ar' else ''}"
    safe = text.replace("<", "&lt;").replace(">", "&gt;")
    st.markdown(f'<div class="{cls}">{safe}</div>', unsafe_allow_html=True)


with session_scope() as s:
    seeded = s.scalar(select(Customer.id).limit(1)) is not None

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("💰 Collections Agent")
    st.caption(f"{settings.company_name} · {settings.currency}")
    st.write(f"**Zoho:** `{settings.zoho_mode}`  **WhatsApp:** `{settings.whatsapp_mode}`  **Email:** `{settings.email_mode}`")
    st.write(f"**LLM:** `{'Groq/Gemini' if (settings.groq_api_key or settings.google_api_key) else 'rules (no key)'}`")
    st.divider()
    if not seeded:
        if st.button("Load demo data", type="primary", use_container_width=True):
            with st.spinner("Seeding customers, invoices and contracts..."):
                seed()
            st.rerun()
    else:
        limit = st.number_input("Customers per run (0 = all)", min_value=0, max_value=200, value=0)
        if st.button("▶ Run collection cycle", type="primary", use_container_width=True):
            with st.spinner("Agents working: risk → contract → outreach → guardrails → supervisor..."):
                res = runs.run_collection_cycle(limit=limit or None)
            st.success(f"Run {res['run_id']}: {res['summary']}")
        if st.button("Check broken promises", use_container_width=True):
            st.info(f"{runs.check_broken_promises()} promise(s) marked broken")

if not seeded:
    st.info("No data yet. Click **Load demo data** in the sidebar.")
    st.stop()

tab_overview, tab_queue, tab_approvals, tab_conv, tab_sim, tab_audit = st.tabs(
    ["📊 Overview", "🎯 Risk queue", "✅ Approvals", "💬 Conversations", "🧪 Simulate customer", "📜 Audit log"])

# ------------------------------------------------------------------ overview
with tab_overview:
    with session_scope() as s:
        k = compute_kpis(s)
        base = s.scalar(select(KpiSnapshot).where(KpiSnapshot.label == "baseline").order_by(KpiSnapshot.id))
        b = base.values if base else {}
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"Overdue balance ({settings.currency})", f"{k['overdue_amount']:,.0f}",
              delta=f"{k['overdue_amount'] - b.get('overdue_amount', k['overdue_amount']):,.3f}", delta_color="inverse")
    c2.metric("DSO (days)", k["dso_days"], delta=round((k["dso_days"] or 0) - (b.get("dso_days") or 0), 1)
              if b.get("dso_days") else None, delta_color="inverse")
    c3.metric("Overdue invoices", k["overdue_invoices"])
    c4.metric("Avg days overdue", k["avg_days_overdue"])
    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Messages sent", k["messages_sent"], help="Outbound WhatsApp + email")
    c6.metric("Auto-sent (no human)", f"{k['auto_sent_pct']}%")
    c7.metric("Promises to pay", k["promises_to_pay"], help=fmt(k["promised_amount"]))
    c8.metric("Pending approvals", k["approvals_pending"])
    c9, c10, c11, c12 = st.columns(4)
    c9.metric("Response rate", f"{k['response_rate_pct']}%")
    c10.metric(f"Collected 30d ({settings.currency})", f"{k['collected_last_30d']:,.0f}")
    c11.metric("Guardrail blocks", k["guardrail_blocks"])
    c12.metric("Approvals decided", k["approvals_decided"])
    if b:
        st.caption(f"Deltas compare against the baseline snapshot taken when data was loaded ({b.get('as_of')}).")

    with session_scope() as s:
        promises = s.execute(select(PaymentPromise, Customer.name).join(Customer,
                             Customer.id == PaymentPromise.customer_id).order_by(PaymentPromise.promised_date)).all()
    if promises:
        st.subheader("Promises to pay")
        st.dataframe(pd.DataFrame([{"customer": n, "amount": fmt(p.amount), "date": p.promised_date,
                                    "instalment": f"{p.installment_no}/{p.installments_total}", "status": p.status}
                                   for p, n in promises]), use_container_width=True, hide_index=True)

# ------------------------------------------------------------------ queue
with tab_queue:
    st.subheader("Customers ranked by risk")
    q = build_queue()
    if q:
        df = pd.DataFrame(q)
        df["outstanding"] = df["outstanding"].map(lambda v: fmt(v))
        df["overdue_invoices"] = df["overdue_invoices"].map(", ".join)
        st.dataframe(df, use_container_width=True, hide_index=True,
                     column_config={"score": st.column_config.ProgressColumn("risk score", min_value=0, max_value=100,
                                                                             format="%d")})
        pick = st.selectbox("Run the agents for one customer", options=[r["customer_id"] for r in q],
                            format_func=lambda cid: next(r["customer"] for r in q if r["customer_id"] == cid))
        if st.button("Run case"):
            res = runs.run_case(pick)
            st.json(res)
    else:
        st.success("No overdue invoices 🎉")

# ------------------------------------------------------------------ approvals
with tab_approvals:
    with session_scope() as s:
        pending = s.scalars(select(Approval).where(Approval.status == ApprovalStatus.pending)
                            .order_by(Approval.created_at)).all()
    st.subheader(f"Approvals inbox ({len(pending)})")
    if not pending:
        st.info("Nothing waiting for you.")
    for a in pending:
        p = a.payload
        with st.expander(f"#{a.id} · {p.get('customer')} · {fmt(a.amount_at_stake)} · {a.channel}/{a.language}",
                         expanded=a == pending[0]):
            st.markdown("".join(f'<span class="reason">{r}</span>' for r in a.reasons), unsafe_allow_html=True)
            risk = p.get("risk", {})
            st.caption(f"Risk {risk.get('score')} ({risk.get('tier')}) · stage {risk.get('stage')}"
                       + (f" · intent: {p['intent']['intent']}" if p.get("intent") else ""))
            if p.get("plan"):
                st.table(pd.DataFrame(p["plan"]["installments"]))
            st.markdown(f"**Subject:** {a.draft_subject}")
            body = st.text_area("Message (edit if needed)", value=a.draft_body, height=260, key=f"body{a.id}")
            note = st.text_input("Note", key=f"note{a.id}")
            b1, b2, b3 = st.columns(3)
            if b1.button("Approve & send", key=f"ap{a.id}", type="primary"):
                action = "edit" if body.strip() != a.draft_body.strip() else "approve"
                r = runs.decide_approval(a.id, action, "dashboard", body if action == "edit" else None, note)
                st.toast(f"{r['status']} → {r['outcome']}")
                st.rerun()
            if b3.button("Reject", key=f"rj{a.id}"):
                runs.decide_approval(a.id, "reject", "dashboard", None, note)
                st.rerun()

# ------------------------------------------------------------------ conversations
with tab_conv:
    with session_scope() as s:
        customers = s.execute(select(Customer.id, Customer.name, Customer.language)).all()
    cid = st.selectbox("Customer", [c[0] for c in customers],
                       format_func=lambda i: next(f"{n} ({lang})" for x, n, lang in customers if x == i))
    with session_scope() as s:
        msgs = s.scalars(select(Message).where(Message.customer_id == cid).order_by(Message.created_at)).all()
        acct = call_tool("zoho", "get_customer_account", {"customer_id": cid})
    left, right = st.columns([2, 1])
    with left:
        if not msgs:
            st.info("No messages yet.")
        for m in msgs:
            tag = "→ sent" if m.direction == "out" else "← customer"
            meta = f"{tag} · {m.channel} · {m.created_at:%Y-%m-%d %H:%M}"
            meta += f" · intent: {m.intent}" if m.intent else ""
            meta += " · auto" if m.direction == "out" and m.auto_sent else (" · approved" if m.direction == "out" else "")
            st.caption(meta)
            bubble(m.body, m.language, m.direction)
    with right:
        st.markdown("**Open invoices**")
        st.dataframe(pd.DataFrame(acct["open_invoices"])[["number", "balance", "due_date", "days_overdue", "status"]]
                     if acct["open_invoices"] else pd.DataFrame(), hide_index=True, use_container_width=True)
        if acct["open_invoices"]:
            inv = st.selectbox("Simulate payment received for", [i["number"] for i in acct["open_invoices"]])
            if st.button("Record payment (Zoho webhook)"):
                bal = next(i["balance"] for i in acct["open_invoices"] if i["number"] == inv)
                st.json(call_tool("zoho", "record_payment", {"invoice_number": inv, "amount": bal}))
                st.rerun()

# ------------------------------------------------------------------ simulate
with tab_sim:
    st.subheader("Simulate an inbound customer reply")
    st.caption("This is exactly what the WhatsApp webhook does when a real customer replies.")
    with session_scope() as s:
        customers = s.execute(select(Customer.id, Customer.name, Customer.language)).all()
    sid = st.selectbox("From customer", [c[0] for c in customers], key="sim_c",
                       format_func=lambda i: next(f"{n} ({lang})" for x, n, lang in customers if x == i))
    examples = ["We will pay next Sunday, sorry for the delay.",
                "Can we pay this in 3 monthly instalments?",
                "We already transferred the amount yesterday.",
                "The invoice amount is wrong, we never received the second delivery.",
                "سنحول المبلغ نهاية الشهر إن شاء الله",
                "نطلب تقسيط المبلغ على 3 أشهر",
                "الفاتورة غير صحيحة، لم نستلم البضاعة"]
    ex = st.selectbox("Example", examples)
    text = st.text_area("Message", value=ex)
    if st.button("Send as customer", type="primary"):
        res = runs.handle_inbound(sid, text)
        st.write(f"**Intent:** `{(res.get('intent') or {}).get('intent')}` · **Outcome:** `{res['outcome']}`")
        if res.get("plan"):
            st.table(pd.DataFrame(res["plan"]["installments"]))
        st.code(" → ".join(res["steps"]), language=None)

# ------------------------------------------------------------------ audit
with tab_audit, session_scope() as s:
    rows = s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(300)).all()
    st.dataframe(pd.DataFrame([{"at": r.created_at, "actor": r.actor, "action": r.action,
                                "customer": r.customer_id, "details": str(r.details)[:200]} for r in rows]),
                 use_container_width=True, hide_index=True)
