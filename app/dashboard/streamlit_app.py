"""Streamlit operations dashboard ("Collections Command Centre").

Run:  streamlit run app/dashboard/streamlit_app.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # allow `streamlit run` from repo root

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.agents.risk import build_queue  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.dashboard.theme import CORAL, CSS, FOREST, delta, esc, kpi  # noqa: E402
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

st.set_page_config(page_title="Collections Command Centre", page_icon="💰", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)
init_db()
S = get_settings()
LLM_ON = bool(S.groq_api_key or S.google_api_key)
ERP_NAME = "Odoo" if S.erp_backend == "odoo" else "Zoho Books"
ERP_MODE = S.odoo_mode if S.erp_backend == "odoo" else S.zoho_mode


def html(block: str) -> None:
    st.markdown(block, unsafe_allow_html=True)


def initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").split() if p[:1].isalpha()]
    return (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper() if parts else "?"


with session_scope() as s:
    seeded = s.scalar(select(Customer.id).limit(1)) is not None

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    html(f"""<div class="brand"><div class="mark">{esc(initials(S.company_name))}</div>
    <div><div class="bname">Collections Agent</div><div class="bsub">{esc(S.company_name)} · {esc(S.currency)}</div></div></div>""")

    def intg(name: str, live: bool, label: str) -> str:
        return f'<div class="intg"><span>{name}</span><span class="pill {"live" if live else "mock"}">{label}</span></div>'

    html('<div class="sect">Integrations</div>'
         + intg(ERP_NAME, ERP_MODE == "live", ERP_MODE)
         + intg("WhatsApp", S.whatsapp_mode == "live", S.whatsapp_mode)
         + intg("Email", S.email_mode == "live", S.email_mode)
         + intg("LLM", LLM_ON, "Groq" if S.groq_api_key else ("Gemini" if S.google_api_key else "rules")))
    if (S.whatsapp_mode == "live" and S.whatsapp_test_recipient) or (S.email_mode == "live" and S.email_test_recipient):
        html('<div class="foot">🧪 Test mode: live messages are redirected to your own number / inbox.</div>')

    html('<div class="sect">Actions</div>')
    if not seeded:
        if st.button("Load demo data", type="primary", use_container_width=True):
            with st.spinner("Seeding customers, invoices and contracts…"):
                seed()
            st.rerun()
    else:
        limit = st.number_input("Customers per run (0 = all)", min_value=0, max_value=200, value=0)
        if st.button("▶  Run collection cycle", type="primary", use_container_width=True):
            with st.spinner("Risk → Contract → Outreach → Guardrails → Supervisor…"):
                res = runs.run_collection_cycle(limit=limit or None)
            st.session_state["last_run"] = res
            st.rerun()
        if st.button("Check broken promises", use_container_width=True):
            st.toast(f"{runs.check_broken_promises()} promise(s) marked broken")
    html('<div class="foot">LangGraph · MCP · RAG · Human-in-the-loop<br>Supervisor + 4 agents</div>')

if not seeded:
    html('<div class="hero"><div><div class="eyebrow">Accounts receivable</div><h1>Collections Command Centre</h1>'
         '<p>No data yet. Click <b>Load demo data</b> in the sidebar.</p></div></div>')
    st.stop()

# ------------------------------------------------------------------ hero
last = st.session_state.get("last_run")
run_txt = (f"Last run <b>{esc(last['run_id'][-6:])}</b> · " + " · ".join(f"{v} {esc(k.replace('_', ' '))}" for k, v in last["summary"].items())
           if last else f"As of <b>{date.today():%d %b %Y}</b>")
html(f"""<div class="hero"><div><div class="eyebrow">Accounts receivable · Bahrain</div>
<h1>Collections Command Centre</h1><p>Agents chase overdue invoices in English &amp; Arabic. You approve what matters.</p></div>
<div class="runpill">{run_txt}</div></div>""")

tab_overview, tab_queue, tab_approvals, tab_conv, tab_sim, tab_audit = st.tabs(
    ["Overview", "Risk queue", "Approvals", "Conversations", "Simulate customer", "Audit log"])

# ------------------------------------------------------------------ overview
with tab_overview:
    with session_scope() as s:
        k = compute_kpis(s)
        base = s.scalar(select(KpiSnapshot).where(KpiSnapshot.label == "baseline").order_by(KpiSnapshot.id))
        b = base.values if base else {}
        pending = k["approvals_pending"]
    html('<div class="kgrid">'
         + kpi("Overdue balance", f"{k['overdue_amount']:,.0f}", delta(k["overdue_amount"], b.get("overdue_amount"), fmt="{:,.0f} BHD"),
               hero=True, unit=S.currency)
         + kpi("DSO", f"{k['dso_days']}", delta(k["dso_days"], b.get("dso_days"), fmt="{:,.1f} days"), unit="days")
         + kpi("Overdue invoices", f"{k['overdue_invoices']}", f"avg {k['avg_days_overdue']} days late")
         + kpi("Awaiting approval", f"{pending}", "needs a human decision" if pending else "inbox clear")
         + "</div>")
    html('<div class="kgrid small">'
         + kpi("Messages sent", f"{k['messages_sent']}", f"{k['auto_sent_pct']}% sent without a human", small=True)
         + kpi("Promises to pay", f"{k['promises_to_pay']}", fmt(k["promised_amount"]), small=True)
         + kpi("Response rate", f"{k['response_rate_pct']}%", f"{k['replies_received']} replies", small=True)
         + kpi("Collected · 30 days", f"{k['collected_last_30d']:,.0f}", f"{k['guardrail_blocks']} guardrail blocks",
               small=True, unit=S.currency)
         + "</div>")

    left, right = st.columns([1.35, 1], gap="medium")
    overdue = call_tool("erp", "list_overdue_invoices")["invoices"]
    with left:
        buckets = {"1–30": 0.0, "31–60": 0.0, "61–90": 0.0, "90+": 0.0}
        for i in overdue:
            d = i["days_overdue"]
            key = "1–30" if d <= 30 else "31–60" if d <= 60 else "61–90" if d <= 90 else "90+"
            buckets[key] += float(i["balance"])
        df = pd.DataFrame({"bucket": list(buckets), "amount": list(buckets.values())})
        chart = (alt.Chart(df).mark_bar(cornerRadiusTopLeft=8, cornerRadiusTopRight=8, size=46)
                 .encode(x=alt.X("bucket:N", sort=list(buckets), title="Days overdue", axis=alt.Axis(labelAngle=0)),
                         y=alt.Y("amount:Q", title=f"{S.currency}", axis=alt.Axis(format=",.0f", grid=True)),
                         color=alt.condition(alt.datum.bucket == "90+", alt.value(CORAL), alt.value(FOREST)),
                         tooltip=[alt.Tooltip("bucket:N"), alt.Tooltip("amount:Q", format=",.3f")])
                 .properties(height=250)
                 .configure_view(strokeWidth=0).configure(background="#FFFDF8")
                 .configure_axis(labelColor="#5E6F65", titleColor="#5E6F65", gridColor="#EFE6D6", domainColor="#E2D6C1"))
        with st.container(key="panel_age"):
            html('<h3 class="ptitle">Overdue by age</h3>')
            st.altair_chart(chart, use_container_width=True)
    with right:
        with session_scope() as s:
            promises = s.execute(select(PaymentPromise, Customer.name).join(Customer, Customer.id == PaymentPromise.customer_id)
                                 .order_by(PaymentPromise.promised_date).limit(8)).all()
        rows = "".join(f"<tr><td>{esc(n)}</td><td class='num'>{esc(fmt(p.amount))}</td><td>{p.promised_date:%d %b}</td>"
                       f"<td><span class='tier {'t-low' if p.status == 'kept' else 't-high' if p.status == 'broken' else 't-medium'}'>"
                       f"{esc(p.status)}</span></td></tr>" for p, n in promises)
        empty = "<tr><td colspan=4 style='color:#5E6F65'>No promises yet. Simulate a customer reply.</td></tr>"
        html(f"<div class='panel'><h3>Promises to pay</h3><table class='lux'><tr><th>Customer</th><th style='text-align:right'>Amount</th>"
             f"<th>Due</th><th>Status</th></tr>{rows or empty}</table></div>")

# ------------------------------------------------------------------ queue
with tab_queue:
    q = build_queue()
    if not q:
        st.success("No overdue invoices 🎉")
    else:
        rows = "".join(
            f"<tr><td><b>{esc(r['customer'])}</b><br><span class='meta'>{esc(', '.join(r['overdue_invoices']))}</span></td>"
            f"<td><span class='lang'>{esc(r['language'].upper())}</span> <span class='meta'>{esc(r['channel'])}</span></td>"
            f"<td><div style='display:flex;align-items:center;gap:10px'><div class='bar'><i style='width:{r['score']}%'></i></div>"
            f"<b>{r['score']}</b></div></td><td><span class='tier t-{esc(r['tier'])}'>{esc(r['tier'])}</span></td>"
            f"<td>{r['stage']} · {esc(r['stage_name'].replace('_', ' '))}</td><td class='num'>{r['max_days_overdue']}d</td>"
            f"<td class='num'><b>{esc(fmt(r['outstanding']))}</b></td></tr>" for r in q)
        html(f"<div class='panel'><h3>Customers ranked by risk</h3><table class='lux wide'><tr><th>Customer</th><th>Lang</th>"
             f"<th>Risk score</th><th>Tier</th><th>Stage</th><th style='text-align:right'>Oldest</th>"
             f"<th style='text-align:right'>Outstanding</th></tr>{rows}</table></div>")
        st.write("")
        c1, c2 = st.columns([3, 1])
        pick = c1.selectbox("Run the agents for one customer", options=[r["customer_id"] for r in q],
                            format_func=lambda cid: next(r["customer"] for r in q if r["customer_id"] == cid))
        c2.write("")
        if c2.button("Run case", type="primary", use_container_width=True):
            res = runs.run_case(pick)
            st.info(f"Outcome: **{res['outcome']}** · " + " → ".join(x for x in res["steps"] if not x.startswith("supervisor")))

# ------------------------------------------------------------------ approvals
with tab_approvals:
    with session_scope() as s:
        pending = s.scalars(select(Approval).where(Approval.status == ApprovalStatus.pending).order_by(Approval.created_at)).all()
    html(f"<h3 style='margin:0 0 12px'>Approvals inbox · {len(pending)}</h3>")
    if not pending:
        st.success("Nothing is waiting for you.")
    for a in pending:
        p = a.payload
        risk = p.get("risk", {})
        with st.expander(f"{p.get('customer')}  ·  {fmt(a.amount_at_stake)}  ·  {a.channel} / {a.language.upper()}",
                         expanded=a == pending[0]):
            top_l, top_r = st.columns([3, 1])
            with top_l:
                html("".join(f'<span class="reason">{esc(r)}</span>' for r in a.reasons))
                html(f"<div class='meta'>Risk {risk.get('score')} ({esc(risk.get('tier'))}) · stage {risk.get('stage')}"
                     + (f" · customer intent: <b>{esc(p['intent']['intent'])}</b>" if p.get("intent") else "") + "</div>")
            with top_r:
                html(f"<div style='text-align:right'><div class='meta'>At stake</div><div class='amt'>{esc(fmt(a.amount_at_stake))}</div></div>")
            if p.get("plan"):
                plan_rows = "".join(f"<tr><td>#{r['no']}</td><td class='num'>{esc(fmt(r['amount']))}</td><td>{esc(r['due'])}</td></tr>"
                                    for r in p["plan"]["installments"])
                html(f"<table class='lux' style='margin:8px 0 12px'><tr><th>Instalment</th><th style='text-align:right'>Amount</th>"
                     f"<th>Due</th></tr>{plan_rows}</table>")
            html(f"<div class='meta' style='margin-top:6px'>Subject</div><div style='font-weight:600;color:#2D493B;margin-bottom:6px'>{esc(a.draft_subject)}</div>")
            body = st.text_area("Message (edit before sending if needed)", value=a.draft_body, height=240, key=f"body{a.id}")
            note = st.text_input("Note for the audit log", key=f"note{a.id}")
            b1, _, b3 = st.columns([1.2, 3, 1])
            if b1.button("Approve & send", key=f"ap{a.id}", type="primary", use_container_width=True):
                action = "edit" if body.strip() != a.draft_body.strip() else "approve"
                r = runs.decide_approval(a.id, action, "dashboard", body if action == "edit" else None, note)
                st.toast(f"{r['status']} → {r['outcome']}")
                st.rerun()
            if b3.button("Reject", key=f"rj{a.id}", use_container_width=True):
                runs.decide_approval(a.id, "reject", "dashboard", None, note)
                st.rerun()

# ------------------------------------------------------------------ conversations
with tab_conv:
    with session_scope() as s:
        customers = s.execute(select(Customer.id, Customer.name, Customer.language)).all()
    cid = st.selectbox("Customer", [c[0] for c in customers],
                       format_func=lambda i: next(f"{n}  ·  {lang.upper()}" for x, n, lang in customers if x == i))
    with session_scope() as s:
        msgs = s.scalars(select(Message).where(Message.customer_id == cid).order_by(Message.created_at)).all()
        cust = s.get(Customer, cid)
        acct = call_tool("erp", "get_customer_account", {"customer_id": cid})
    left, right = st.columns([1.7, 1], gap="large")
    with left:
        if not msgs:
            html("<div class='panel meta'>No messages yet. Run a collection cycle or simulate a reply.</div>")
        bubbles = []
        for m in msgs:
            who = "out" if m.direction == "out" else "in"
            av = "GS" if who == "out" else initials(cust.contact_person)
            tag = (("auto" if m.auto_sent else "approved") if who == "out" else f"intent: {m.intent or '—'}")
            rtl = " rtl" if m.language == "ar" else ""
            bubbles.append(f"<div class='bubble-row {who}'><div class='av'>{esc(av)}</div><div class='bubble{rtl}'>{esc(m.body)}"
                           f"<span class='bm'>{esc(m.channel)} · {m.created_at:%d %b %H:%M} · {esc(tag)}</span></div></div>")
        if bubbles:
            html(f"<div class='panel'><div class='chat'>{''.join(bubbles)}</div></div>")
    with right:
        inv_rows = "".join(f"<tr><td>{esc(i['number'])}</td><td class='num'>{esc(fmt(i['balance']))}</td>"
                           f"<td class='num'>{i['days_overdue']}d</td></tr>" for i in acct["open_invoices"])
        html(f"<div class='panel'><h3>{esc(cust.name)}</h3><div class='meta'>{esc(cust.contact_person)} · {esc(cust.preferred_channel)} · "
             f"credit {esc(fmt(cust.credit_limit))}</div><br><table class='lux'><tr><th>Invoice</th><th style='text-align:right'>Balance</th>"
             f"<th style='text-align:right'>Late</th></tr>{inv_rows or '<tr><td colspan=3>All paid ✔</td></tr>'}</table></div>")
        if acct["open_invoices"]:
            inv = st.selectbox("Simulate a payment received for", [i["number"] for i in acct["open_invoices"]])
            if st.button(f"Record payment ({ERP_NAME})", use_container_width=True):
                bal = next(i["balance"] for i in acct["open_invoices"] if i["number"] == inv)
                call_tool("erp", "record_payment", {"invoice_number": inv, "amount": bal})
                st.rerun()

# ------------------------------------------------------------------ simulate
with tab_sim:
    html("<h3 style='margin:0'>Simulate an inbound reply</h3><p class='meta'>Exactly what the WhatsApp webhook does when a real customer answers.</p>")
    with session_scope() as s:
        customers = s.execute(select(Customer.id, Customer.name, Customer.language)).all()
    c1, c2 = st.columns(2)
    sid = c1.selectbox("From customer", [c[0] for c in customers], key="sim_c",
                       format_func=lambda i: next(f"{n}  ·  {lang.upper()}" for x, n, lang in customers if x == i))
    examples = ["We will pay next Sunday, sorry for the delay.",
                "Can we pay this in 3 monthly instalments?",
                "We already transferred the amount yesterday.",
                "The invoice amount is wrong, we never received the second delivery.",
                "سنحول المبلغ نهاية الشهر إن شاء الله",
                "نطلب تقسيط المبلغ على 3 أشهر",
                "الفاتورة غير صحيحة، لم نستلم البضاعة"]
    ex = c2.selectbox("Example", examples)
    text = st.text_area("Message", value=ex, height=90)
    if st.button("Send as customer", type="primary"):
        res = runs.handle_inbound(sid, text)
        html(f"<div class='panel'><span class='reason'>intent: {esc((res.get('intent') or {}).get('intent'))}</span>"
             f"<span class='reason' style='background:#DDE8DF;color:#2D493B;border-color:#B9CDBE'>outcome: {esc(res['outcome'])}</span>"
             f"<div class='meta' style='margin-top:8px'>{esc(' → '.join(x for x in res['steps'] if not x.startswith('supervisor')))}</div></div>")
        if res.get("plan"):
            plan_rows = "".join(f"<tr><td>#{r['no']}</td><td class='num'>{esc(fmt(r['amount']))}</td><td>{esc(r['due'])}</td></tr>"
                                for r in res["plan"]["installments"])
            html(f"<table class='lux' style='margin-top:12px'><tr><th>Instalment</th><th style='text-align:right'>Amount</th>"
                 f"<th>Due</th></tr>{plan_rows}</table>")

# ------------------------------------------------------------------ audit
with tab_audit, session_scope() as s:
    rows = s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(300)).all()
    st.dataframe(pd.DataFrame([{"at": r.created_at, "actor": r.actor, "action": r.action,
                                "customer": r.customer_id, "details": str(r.details)[:200]} for r in rows]),
                 use_container_width=True, hide_index=True)
