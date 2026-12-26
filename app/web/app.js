/* AI Collections Agent · web dashboard (vanilla JS, no build step) */
"use strict";

// ------------------------------------------------------------------ icons (lucide-style)
const ICONS = {
  grid: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5h13L22 12v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6z"/>',
  flask: '<path d="M9 3h6M10 3v6L4.5 18.5A2 2 0 0 0 6.2 21h11.6a2 2 0 0 0 1.7-2.5L14 9V3"/><path d="M7 15h10"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  play: '<path d="M7 4v16l13-8z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z"/>',
  chevron: '<path d="m15 18-6-6 6-6"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  wallet: '<path d="M19 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0 0 4h14a2 2 0 0 1 2 2v4h-4a2 2 0 0 0 0 4h4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
  alert: '<path d="M12 3 2 21h20z"/><path d="M12 10v4M12 17.5v.5"/>',
  zap: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
  chat: '<path d="M21 12a8 8 0 0 1-11.8 7L4 20l1.1-4.6A8 8 0 1 1 21 12z"/>',
  users: '<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 14 0M16 3.5a4 4 0 0 1 0 9M22 21a7 7 0 0 0-4-6.3"/>',
  coins: '<circle cx="9" cy="9" r="6"/><path d="M15.5 9.5a6 6 0 1 1-6 6"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m10.8 12.2 9.2-9.2M17 6l3 3M14 9l2 2"/>',
};
const ic = (name, size = 18, sw = 1.8) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;

// ------------------------------------------------------------------ helpers
const $ = (sel, root = document) => root.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const isAr = (t) => /[\u0600-\u06FF]/.test(t || "") && ((t.match(/[\u0600-\u06FF]/g) || []).length / Math.max(1, (t.match(/\w|[\u0600-\u06FF]/g) || []).length)) > 0.3;
const initials = (n) => (n || "?").replace(/[^A-Za-z\u0600-\u06FF ]/g, " ").trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
let CUR = "BHD";
const money = (v, d = 3) => `${CUR} ${Number(v || 0).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d })}`;
const short = (v) => Number(v || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
const ago = (iso) => {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now"; if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`; return `${Math.floor(s / 86400)}d ago`;
};
const fmtDate = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
const humanize = (s) => String(s || "").replace(/_/g, " ");
const store = { get: (k, d) => { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } },
                set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } } };

let CFG = null;
let API_KEY = null;

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  if (opts.method && opts.method !== "GET") headers["X-API-Key"] = API_KEY || "";
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401) { await askKey(); return api(path, opts); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `${res.status} ${res.statusText}`);
  return data;
}

function toast(msg, kind = "ok") {
  const el = document.createElement("div");
  el.className = `toast ${kind === "err" ? "err" : ""}`;
  el.innerHTML = `<span class="ti">${ic(kind === "err" ? "alert" : "check", 15, 2.2)}</span><span>${msg}</span>`;
  $("#toasts").appendChild(el);
  setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 320); }, 3800);
}

function askKey() {
  return new Promise((resolve) => {
    const m = document.createElement("div");
    m.className = "modal";
    m.innerHTML = `<div class="box"><h3>${ic("key")} Unlock actions</h3><p>Enter the API key from your <code>.env</code> (API_KEY) to run agents and approve messages.</p>
      <input id="keyin" type="password" placeholder="API key" autocomplete="off"><button class="btn btn-primary" id="keyok" style="width:100%">Unlock</button></div>`;
    document.body.appendChild(m);
    const done = () => { API_KEY = $("#keyin", m).value.trim(); try { sessionStorage.setItem("apikey", API_KEY); } catch (e) {} m.remove(); resolve(); };
    $("#keyok", m).onclick = done;
    $("#keyin", m).onkeydown = (e) => e.key === "Enter" && done();
    $("#keyin", m).focus();
  });
}

function countUp(root = document) {
  root.querySelectorAll("[data-count]").forEach((el) => {
    const target = parseFloat(el.dataset.count), dec = parseInt(el.dataset.dec || "0", 10), t0 = performance.now(), dur = 900;
    const step = (t) => {
      const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      el.textContent = (target * e).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec });
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
}

// ------------------------------------------------------------------ shell
const ROUTES = [
  { id: "overview", label: "Overview", icon: "grid", render: renderOverview },
  { id: "queue", label: "Risk queue", icon: "target", render: renderQueue },
  { id: "approvals", label: "Approvals", icon: "shield", render: renderApprovals },
  { id: "inbox", label: "Conversations", icon: "inbox", render: renderInbox },
  { id: "simulate", label: "Simulate reply", icon: "flask", render: renderSimulate },
  { id: "activity", label: "Activity", icon: "activity", render: renderActivity },
];
let pendingCount = 0;

function renderNav() {
  const cur = (location.hash.slice(2) || "overview").split("/")[0];
  $("#nav").innerHTML = ROUTES.map((r) => `<a href="#/${r.id}" class="${r.id === cur ? "active" : ""}" title="${r.label}">
      ${ic(r.icon, 19)}<span class="nav-label">${r.label}</span>
      ${r.id === "approvals" && pendingCount ? `<span class="count">${pendingCount}</span><span class="dot on"></span>` : ""}</a>`).join("");
  const route = ROUTES.find((r) => r.id === cur) || ROUTES[0];
  $("#crumbs").innerHTML = `${esc(CFG?.company || "")} &nbsp;/&nbsp; <b>${route.label}</b>`;
}

function renderIntegrations() {
  $("#integrations").innerHTML = CFG.integrations.map((i) => `<div class="intg"><span>${esc(i.name)}</span>
      <span class="st ${i.mode === "live" ? "live" : ""}"><i></i>${esc(i.mode === "live" ? (i.note || "live") : i.mode)}</span></div>`).join("");
}

function setTheme(t) {
  document.documentElement.dataset.theme = t; store.set("theme", t);
  $("#theme").innerHTML = ic(t === "dark" ? "sun" : "moon");
}

function setMini(on) {
  $("#shell").classList.toggle("mini", on); store.set("sidebar-mini", on ? "1" : "0");
  $("#collapse").setAttribute("aria-expanded", String(!on));
}

async function refreshPending() {
  try { pendingCount = (await api("/approvals")).length; } catch (e) { pendingCount = 0; }
  renderNav();
}

async function route() {
  renderNav();
  const cur = (location.hash.slice(2) || "overview").split("/");
  const r = ROUTES.find((x) => x.id === cur[0]) || ROUTES[0];
  const view = $("#view");
  view.innerHTML = `<div class="page"><div class="sk" style="height:34px;width:280px;margin:12px 0 24px"></div>
    <div class="grid g-4">${'<div class="sk" style="height:128px"></div>'.repeat(4)}</div>
    <div class="sk" style="height:320px;margin-top:16px"></div></div>`;
  $("#shell").classList.remove("mobile-open");
  try { await r.render(view, cur.slice(1)); } catch (e) { view.innerHTML = `<div class="page"><div class="card empty">${ic("alert", 28)}Could not load: ${esc(e.message)}</div></div>`; }
  window.scrollTo({ top: 0 });
}

// ------------------------------------------------------------------ run cycle (animated agent stepper)
async function runCycle() {
  const btn = $("#run");
  btn.disabled = true; btn.innerHTML = `<span class="spin"></span> Running…`;
  const steps = [["target", "Risk agent", "scoring the portfolio"], ["file", "Contract agent", "reading contracts (RAG)"],
                 ["send", "Outreach agent", "drafting EN / AR messages"], ["shield", "Guardrails", "checking amounts & tone"],
                 ["users", "Supervisor", "routing & approvals"]];
  const ov = document.createElement("div");
  ov.className = "runner";
  ov.innerHTML = `<div class="box"><h3>Collection cycle running</h3><p>Every customer case flows through the agent graph.</p>
    <div class="agents">${steps.map((s, i) => `<div class="agent" data-i="${i}"><span class="ai">${ic(s[0], 15)}</span><b>${s[1]}</b><small>${s[2]}</small></div>`).join("")}</div></div>`;
  document.body.appendChild(ov);
  let i = 0;
  const tick = setInterval(() => {
    ov.querySelectorAll(".agent").forEach((el, j) => { el.classList.toggle("active", j === i % steps.length); el.classList.toggle("done", j < i % steps.length); });
    i++;
  }, 520);
  try {
    const res = await api("/runs/collection", { method: "POST", body: JSON.stringify({}) });
    const s = res.summary || {};
    clearInterval(tick);
    ov.querySelectorAll(".agent").forEach((el) => { el.classList.remove("active"); el.classList.add("done"); });
    await new Promise((r) => setTimeout(r, 450));
    toast(`${res.customers} customers processed · ${s.sent || 0} sent · ${s.pending_approval || 0} awaiting approval`);
  } catch (e) { clearInterval(tick); toast(e.message, "err"); }
  ov.remove();
  btn.disabled = false; btn.innerHTML = `${ic("play", 15)} Run collection cycle`;
  await refreshPending(); route();
}

// ------------------------------------------------------------------ OVERVIEW
function delta(now, base, lowerBetter = true, unit = "") {
  if (now == null || base == null) return "";
  const d = now - base;
  if (Math.abs(d) < 1e-9) return `<span>No change vs baseline</span>`;
  const good = (d < 0) === lowerBetter;
  return `<span class="delta ${good ? "good" : "bad"}">${d < 0 ? "▼" : "▲"} ${short(Math.abs(d))}${unit}</span><span>vs baseline</span>`;
}

function donut(tiers) {
  const order = [["critical", "#FF7F50"], ["high", "#F5B48F"], ["medium", "#D9B36C"], ["low", "var(--tier-low)"]];
  const real = order.reduce((a, [k]) => a + (tiers[k] || 0), 0), total = real || 1;
  const R = 46, C = 2 * Math.PI * R;
  let off = 0;
  const arcs = order.map(([k, col]) => {
    const len = ((tiers[k] || 0) / total) * C;
    const s = `<circle r="${R}" cx="60" cy="60" fill="none" stroke="${col}" stroke-width="16" stroke-dasharray="0 ${C}" data-dash="${len} ${C - len}" stroke-dashoffset="${-off}" transform="rotate(-90 60 60)"/>`;
    off += len; return s;
  }).join("");
  return `<div class="donut-wrap"><svg class="donut" width="120" height="120" viewBox="0 0 120 120"><circle r="${R}" cx="60" cy="60" fill="none" stroke="var(--line-2)" stroke-width="16"/>${arcs}
      <text x="60" y="58" text-anchor="middle" font-size="22" font-weight="600" fill="currentColor">${real}</text>
      <text x="60" y="76" text-anchor="middle" font-size="10.5" fill="var(--ink-3)">customers</text></svg>
    <div class="legend">${order.map(([k, col]) => `<div><i style="background:${col}"></i>${k[0].toUpperCase() + k.slice(1)}<b class="num">${tiers[k] || 0}</b></div>`).join("")}</div></div>`;
}

const ACT = {
  message_sent: ["send", "Message sent"], approval_requested: ["shield", "Approval requested", true], approval_approved: ["check", "Approved by a manager"],
  approval_edited: ["check", "Edited & approved"], approval_rejected: ["x", "Rejected", true], guardrail_violation: ["alert", "Guardrail blocked a draft", true],
  collection_run_started: ["play", "Collection cycle started"], collection_run_finished: ["zap", "Collection cycle finished"], send_failed: ["alert", "Send failed", true],
  promises_broken: ["clock", "Promises marked broken", true],
};

function actRow(a) {
  const [icon, label, hot] = ACT[a.action] || ["activity", humanize(a.action)];
  let extra = a.customer || "";
  if (a.action === "message_sent") extra = `${a.customer || ""} · ${a.details.channel} · ${a.details.auto ? "auto" : "approved"}`;
  if (a.action === "collection_run_finished") extra = Object.entries(a.details.summary || {}).map(([k, v]) => `${v} ${humanize(k)}`).join(" · ");
  if (a.action === "approval_requested") extra = `${a.customer || ""} · ${(a.details.reasons || [])[0] || ""}`;
  return `<div class="tl"><span class="ic ${hot ? "coral" : ""}">${ic(icon, 15)}</span><div><b>${esc(label)}</b><p>${esc(extra)}</p></div><time>${ago(a.at)}</time></div>`;
}

async function renderOverview(view) {
  const d = await api("/api/ui/overview");
  const k = d.kpis, b = d.baseline || {};
  const maxAge = Math.max(1, ...d.ageing.map((x) => x.amount));
  const maxF = Math.max(1, ...d.funnel.map((x) => x.value));
  const hour = new Date().getHours();
  view.innerHTML = `<div class="page">
    <div class="page-head"><div><div class="eyebrow">Accounts receivable · ${esc(CFG.currency)}</div>
      <h1>Good ${hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening"}</h1>
      <p>${pendingCount ? `<b>${pendingCount}</b> message${pendingCount > 1 ? "s" : ""} waiting for your approval.` : "Agents are on it. Nothing needs you right now."}</p></div>
      ${pendingCount ? `<a class="btn btn-primary" href="#/approvals">${ic("shield", 16)} Review approvals</a>` : ""}</div>

    <div class="grid g-4 stagger">
      <div class="card kpi hero"><div class="lab"><span class="ico">${ic("wallet", 15)}</span>Overdue balance</div>
        <div class="val num"><span data-count="${k.overdue_amount}">0</span><small>${esc(CFG.currency)}</small></div>
        <div class="foot">${delta(k.overdue_amount, b.overdue_amount)}</div></div>
      <div class="card kpi"><div class="lab"><span class="ico">${ic("clock", 15)}</span>Days sales outstanding</div>
        <div class="val num"><span data-count="${k.dso_days || 0}" data-dec="1">0</span><small>days</small></div>
        <div class="foot">${delta(k.dso_days, b.dso_days, true, "d")}</div></div>
      <div class="card kpi"><div class="lab"><span class="ico">${ic("file", 15)}</span>Overdue invoices</div>
        <div class="val num"><span data-count="${k.overdue_invoices}">0</span></div>
        <div class="foot">avg ${k.avg_days_overdue} days late</div></div>
      <div class="card kpi"><div class="lab"><span class="ico">${ic("zap", 15)}</span>Automation rate</div>
        <div class="val num"><span data-count="${k.auto_sent_pct}" data-dec="0">0</span><small>%</small></div>
        <div class="foot">${k.messages_sent} messages · ${k.approvals_decided} human decisions</div></div>
    </div>

    <div class="grid g-main" style="margin-top:16px">
      <div class="card"><div class="card-head"><div><h3>Overdue by age</h3><div class="sub">Outstanding balance per ageing bucket</div></div>
        <span class="pill p-muted num">${money(k.overdue_amount, 0)}</span></div>
        <div class="bars">${d.ageing.map((x, i) => `<div class="bar-col"><span class="bv num">${short(x.amount)}</span>
          <div class="bar ${x.bucket === "90+" ? "hot" : ""}" style="height:${Math.max(3, (x.amount / maxAge) * 100)}%;animation-delay:${i * 0.08}s" data-tip="${x.count} invoices · ${money(x.amount)}"></div>
          <span class="bl">${x.bucket} days</span></div>`).join("")}</div></div>
      <div class="card"><div class="card-head"><div><h3>Risk mix</h3><div class="sub">Customers with overdue invoices</div></div></div>${donut(d.tiers)}</div>
    </div>

    <div class="grid g-3" style="margin-top:16px">
      <div class="card"><div class="card-head"><div><h3>Collection funnel</h3><div class="sub">From queue to promise</div></div></div>
        <div class="funnel">${d.funnel.map((f, i) => `<div class="f-row"><span>${f.label}</span><div class="f-track"><div class="f-fill" style="width:${(f.value / maxF) * 100}%;animation-delay:${i * 0.1}s"></div></div><b class="num">${f.value}</b></div>`).join("")}</div></div>
      <div class="card"><div class="card-head"><div><h3>Promises to pay</h3><div class="sub">${k.promises_to_pay} captured · ${money(k.promised_amount, 0)}</div></div></div>
        <div class="list">${d.promises.length ? d.promises.map((p) => `<div class="li"><span class="avatar">${initials(p.customer)}</span><div><div class="t">${esc(p.customer)}</div>
          <div class="s">${fmtDate(p.date)} · instalment ${esc(p.installment)}</div></div><div class="r"><b class="num">${money(p.amount, 0)}</b><div><span class="pill ${p.status === "kept" ? "t-low" : p.status === "broken" ? "t-high" : "p-muted"}">${esc(p.status)}</span></div></div></div>`).join("")
          : `<div class="empty">${ic("calendar", 26)}No promises yet.<br>Simulate a customer reply to see one.</div>`}</div></div>
      <div class="card"><div class="card-head"><div><h3>Live activity</h3><div class="sub">What the agents just did</div></div></div>
        <div class="timeline" style="padding-top:4px">${d.activity.length ? d.activity.slice(0, 6).map(actRow).join("") : `<div class="empty">${ic("activity", 26)}Run a collection cycle to start.</div>`}</div></div>
    </div></div>`;
  countUp(view);
  requestAnimationFrame(() => view.querySelectorAll("circle[data-dash]").forEach((c) => c.setAttribute("stroke-dasharray", c.dataset.dash)));
}

// ------------------------------------------------------------------ RISK QUEUE
let queueFilter = "all", queueSearch = "";
async function renderQueue(view) {
  const q = await api("/queue");
  view.innerHTML = `<div class="page">
    <div class="page-head"><div><div class="eyebrow">Risk agent</div><h1>Risk queue</h1><p>${q.length} customers with overdue invoices, riskiest first.</p></div></div>
    <div class="card" style="overflow:hidden">
      <div class="toolbar"><label class="search">${ic("search", 16)}<input id="qs" placeholder="Search customers or invoices" value="${esc(queueSearch)}"></label>
        <div class="chips">${["all", "critical", "high", "medium", "low"].map((t) => `<button class="chip ${queueFilter === t ? "on" : ""}" data-t="${t}">${t[0].toUpperCase() + t.slice(1)}</button>`).join("")}</div></div>
      <div style="overflow-x:auto"><table class="table"><thead><tr><th>Customer</th><th>Risk score</th><th>Tier</th><th>Stage</th><th class="right">Oldest</th><th class="right">Outstanding</th><th></th></tr></thead><tbody id="qrows"></tbody></table></div>
    </div></div>`;
  const draw = () => {
    const rows = q.filter((r) => (queueFilter === "all" || r.tier === queueFilter) &&
      (!queueSearch || (r.customer + " " + r.overdue_invoices.join(" ")).toLowerCase().includes(queueSearch.toLowerCase())));
    $("#qrows").innerHTML = rows.length ? rows.map((r, i) => `<tr style="animation-delay:${Math.min(i, 12) * 0.03}s">
      <td><div class="who"><span class="avatar">${initials(r.customer)}</span><div><b>${esc(r.customer)}</b><small><span class="lang">${esc(r.language.toUpperCase())}</span> &nbsp;${esc(r.channel)} · ${esc(r.overdue_invoices.join(", "))}</small></div></div></td>
      <td><div class="score"><div class="track"><div class="fill" style="width:${r.score}%"></div></div><b class="num">${r.score}</b></div></td>
      <td><span class="pill t-${esc(r.tier)}">${esc(r.tier)}</span></td>
      <td><div class="stage">${[1, 2, 3, 4].map((n) => `<i class="${n <= r.stage ? "on" : ""} ${n <= r.stage && r.stage >= 3 ? "hot" : ""}"></i>`).join("")}<span>${esc(humanize(r.stage_name))}</span></div></td>
      <td class="right num">${r.max_days_overdue}d</td><td class="right"><b class="num">${money(r.outstanding)}</b></td>
      <td class="right"><button class="btn btn-ghost btn-sm" data-run="${r.customer_id}">${ic("play", 13)} Run</button></td></tr>`).join("")
      : `<tr><td colspan="7"><div class="empty">${ic("search", 26)}No customers match.</div></td></tr>`;
  };
  draw();
  $("#qs").oninput = (e) => { queueSearch = e.target.value; draw(); };
  view.querySelectorAll(".chip").forEach((c) => (c.onclick = () => { queueFilter = c.dataset.t; view.querySelectorAll(".chip").forEach((x) => x.classList.toggle("on", x === c)); draw(); }));
  $("#qrows").onclick = async (e) => {
    const b = e.target.closest("[data-run]"); if (!b) return;
    b.disabled = true; b.innerHTML = `<span class="spin"></span>`;
    try {
      const r = await api(`/runs/customer/${b.dataset.run}`, { method: "POST" });
      toast(r.outcome === "pending_approval" ? "Draft is waiting for your approval" : `Outcome: ${humanize(r.outcome)}`);
      await refreshPending();
    } catch (err) { toast(err.message, "err"); }
    b.disabled = false; b.innerHTML = `${ic("play", 13)} Run`;
  };
}

// ------------------------------------------------------------------ APPROVALS
let selApproval = null;
async function renderApprovals(view) {
  const items = await api("/approvals");
  pendingCount = items.length; renderNav();
  if (!items.length) {
    view.innerHTML = `<div class="page"><div class="page-head"><div><div class="eyebrow">Human in the loop</div><h1>Approvals</h1><p>Inbox zero.</p></div></div>
      <div class="card empty" style="padding:60px">${ic("check", 34)}<b style="color:var(--ink);font-size:15px">Nothing is waiting for you</b><br>Pre-legal notices, payment plans, disputes and high-value cases will land here.</div></div>`;
    return;
  }
  if (!items.find((a) => a.id === selApproval)) selApproval = items[0].id;
  view.innerHTML = `<div class="page">
    <div class="page-head"><div><div class="eyebrow">Human in the loop</div><h1>Approvals</h1><p>${items.length} draft${items.length > 1 ? "s" : ""} paused by the supervisor. Nothing is sent until you decide.</p></div></div>
    <div class="split"><div class="a-list stagger" id="alist"></div><div id="adetail"></div></div></div>`;
  const list = () => {
    $("#alist").innerHTML = items.map((a) => `<div class="a-item ${a.id === selApproval ? "on" : ""}" data-id="${a.id}">
      <div class="top"><span class="avatar ${a.intent ? "coral" : ""}">${initials(a.customer)}</span><div><b>${esc(a.customer)}</b><div style="font-size:12px;color:var(--ink-3)">${esc(a.channel)} · ${esc(a.language.toUpperCase())} · ${ago(a.created_at)}</div></div>
      <span class="amt num">${money(a.amount_at_stake, 0)}</span></div>
      <div class="why">${a.reasons.slice(0, 2).map((r) => `<span class="reason">${esc(r.length > 38 ? r.slice(0, 36) + "…" : r)}</span>`).join("")}${a.reasons.length > 2 ? `<span class="pill p-muted">+${a.reasons.length - 2}</span>` : ""}</div></div>`).join("");
  };
  const detail = () => {
    const a = items.find((x) => x.id === selApproval); if (!a) return;
    const rtl = isAr(a.body);
    $("#adetail").innerHTML = `<div class="card detail" style="animation:rise .35s var(--ease) both">
      <div class="detail-head"><span class="avatar lg">${initials(a.customer)}</span><div><h2>${esc(a.customer)}</h2>
        <div style="color:var(--ink-3);font-size:12.5px;margin-top:3px">${ic(a.channel === "email" ? "mail" : "chat", 13)} ${esc(a.channel)} · ${esc(a.language === "ar" ? "Arabic" : "English")}</div></div>
        <div class="big"><span style="font-size:12px;color:var(--ink-3)">At stake</span><b class="num">${money(a.amount_at_stake)}</b></div></div>
      <div style="padding:14px 22px 4px;display:flex;gap:6px;flex-wrap:wrap">${a.reasons.map((r) => `<span class="reason">${ic("alert", 12, 2.2)} ${esc(r)}</span>`).join("")}</div>
      <div class="meta-row"><span>Risk<b class="num">${a.risk?.score ?? "—"}</b></span><span>Tier<b>${esc(a.risk?.tier || "—")}</b></span><span>Stage<b>${a.risk?.stage ?? "—"}</b></span>
        ${a.intent ? `<span>Customer intent<b>${esc(humanize(a.intent.intent))}</b></span>` : ""}</div>
      <div class="editor">
        ${a.plan ? `<label>Proposed payment plan</label><table class="mini-table">${a.plan.installments.map((r) => `<tr><td>Instalment ${r.no}</td><td>${fmtDate(r.due)}</td><td class="num"><b>${money(r.amount)}</b></td></tr>`).join("")}</table>` : ""}
        <p class="subj">${esc(a.subject || "")}</p>
        <label for="abody">Message <span style="font-weight:400;color:var(--ink-3)">· edit before sending if needed (re-checked by guardrails)</span></label>
        <textarea id="abody" rows="11" class="${rtl ? "rtl" : ""}" dir="${rtl ? "rtl" : "ltr"}">${esc(a.body)}</textarea></div>
      <div class="actions"><button class="btn btn-primary" id="approve">${ic("send", 15)} Approve &amp; send</button>
        <button class="btn btn-danger" id="reject">${ic("x", 15)} Reject</button><span class="hint" id="ahint">${a.body.length} characters</span></div></div>`;
    $("#abody").oninput = (e) => ($("#ahint").textContent = `${e.target.value.length} characters${e.target.value.trim() !== a.body.trim() ? " · edited" : ""}`);
    const decide = async (action) => {
      const body = $("#abody").value;
      const act = action === "approve" && body.trim() !== a.body.trim() ? "edit" : action;
      const btn = action === "approve" ? $("#approve") : $("#reject");
      btn.disabled = true; btn.innerHTML = `<span class="spin"></span>`;
      try {
        const r = await api(`/approvals/${a.id}/decision`, { method: "POST", body: JSON.stringify({ action: act, body: act === "edit" ? body : null, user: "dashboard" }) });
        toast(r.outcome === "sent" ? `Sent to ${esc(a.customer)}` : r.outcome === "rejected" ? "Rejected. Nothing was sent." : `Outcome: ${esc(humanize(r.outcome))}`, r.outcome?.startsWith("blocked") ? "err" : "ok");
        const el = $(`.a-item[data-id="${a.id}"]`); el?.classList.add("leaving");
        await new Promise((res) => setTimeout(res, 380));
        selApproval = null; await renderApprovals(view);
      } catch (e) { toast(e.message, "err"); btn.disabled = false; }
    };
    $("#approve").onclick = () => decide("approve");
    $("#reject").onclick = () => decide("reject");
  };
  list(); detail();
  $("#alist").onclick = (e) => { const it = e.target.closest(".a-item"); if (!it) return; selApproval = +it.dataset.id; list(); detail(); };
}

// ------------------------------------------------------------------ CONVERSATIONS
let selCustomer = null, convoSearch = "";
async function renderInbox(view, args) {
  const people = await api("/api/ui/customers");
  if (args && args[0]) selCustomer = +args[0];
  if (!people.find((p) => p.id === selCustomer)) selCustomer = (people.find((p) => p.last) || people[0])?.id;
  view.innerHTML = `<div class="page" style="padding-bottom:24px">
    <div class="page-head" style="margin-bottom:16px"><div><div class="eyebrow">WhatsApp &amp; email</div><h1>Conversations</h1></div></div>
    <div class="card inbox"><div class="convos"><label class="search">${ic("search", 16)}<input id="cs" placeholder="Search" value="${esc(convoSearch)}"></label><div class="convo-list" id="clist"></div></div>
      <div class="thread" id="thread"></div><div class="side-panel" id="cpanel"></div></div></div>`;
  const drawList = () => {
    const rows = people.filter((p) => !convoSearch || p.name.toLowerCase().includes(convoSearch.toLowerCase()));
    $("#clist").innerHTML = rows.map((p) => `<div class="convo ${p.id === selCustomer ? "on" : ""}" data-id="${p.id}"><span class="avatar ${p.tier === "critical" ? "coral" : ""}">${initials(p.name)}</span>
      <div class="body"><div class="row"><b>${esc(p.name)}</b><time>${p.last ? ago(p.last.at) : ""}</time></div>
      <p class="${p.last && isAr(p.last.body) ? "rtl" : ""}">${p.last ? (p.last.direction === "in" ? "↩ " : "") + esc(p.last.body.split("\n").find((l) => l.trim() && !/^(dear|السيد)/i.test(l)) || p.last.body) : "<i>No messages yet</i>"}</p></div></div>`).join("");
  };
  const drawThread = async () => {
    const d = await api(`/api/ui/customers/${selCustomer}`);
    const c = d.customer;
    let lastDay = "";
    const msgs = d.messages.map((m) => {
      const day = new Date(m.at).toDateString();
      const divider = day !== lastDay ? `<span class="day">${new Date(m.at).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })}</span>` : "";
      lastDay = day;
      const tag = m.direction === "out" ? (m.auto_sent ? `${ic("zap", 12)} auto` : `${ic("check", 12)} approved`) : (m.intent ? `intent · ${esc(humanize(m.intent))}` : "");
      return `${divider}<div class="msg ${m.direction}"><div class="bubble ${isAr(m.body) ? "rtl" : ""}">${esc(m.body)}</div>
        <div class="meta">${ic(m.channel === "email" ? "mail" : "chat", 12)} ${esc(m.channel)} · ${new Date(m.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })} ${tag ? "· " + tag : ""}</div></div>`;
    }).join("");
    $("#thread").innerHTML = `<div class="thread-head"><span class="avatar">${initials(c.name)}</span><div><b>${esc(c.name)}</b><small>${esc(c.contact_person)} · ${esc(c.preferred_channel)} · ${esc(c.phone || c.email)}</small></div>
        <a class="btn btn-ghost btn-sm" style="margin-left:auto" href="#/simulate/${c.id}">${ic("flask", 13)} Simulate reply</a></div>
      <div class="msgs" id="msgs">${msgs || `<div class="empty" style="margin:auto">${ic("chat", 30)}No messages with ${esc(c.name)} yet.</div>`}</div>`;
    const box = $("#msgs"); box.scrollTop = box.scrollHeight;
    const r = d.risk, score = r?.score ?? 0, R = 34, C = 2 * Math.PI * R;
    $("#cpanel").innerHTML = `<div style="display:flex;align-items:center;gap:14px"><div class="ring"><svg width="84" height="84"><circle r="${R}" cx="42" cy="42" fill="none" stroke="var(--line-2)" stroke-width="8"/>
        <circle r="${R}" cx="42" cy="42" fill="none" stroke="${score >= 55 ? "var(--coral)" : "var(--forest)"}" stroke-width="8" stroke-linecap="round" stroke-dasharray="${(score / 100) * C} ${C}" transform="rotate(-90 42 42)"/></svg><b class="num">${r ? score : "–"}</b></div>
        <div><div style="font-size:12px;color:var(--ink-3)">Risk score</div>${r ? `<span class="pill t-${esc(r.tier)}">${esc(r.tier)}</span><div style="font-size:12px;color:var(--ink-3);margin-top:6px">${esc(humanize(r.stage_name))}</div>` : `<span class="pill t-low">no overdue</span>`}</div></div>
      <h4>Open invoices</h4>${d.open_invoices.length ? d.open_invoices.map((i) => `<div class="inv"><div><b class="num">${esc(i.number)}</b><small>due ${fmtDate(i.due_date)} · ${i.days_overdue}d late</small></div>
        <div class="r"><b class="num">${money(i.balance)}</b><button class="btn btn-ghost btn-sm" style="margin-top:6px;height:26px;font-size:12px" data-pay="${esc(i.number)}">Mark paid</button></div></div>`).join("") : `<div style="color:var(--ink-3);font-size:13px">All paid ${ic("check", 14)}</div>`}
      <h4>Contact</h4><div style="font-size:13px;line-height:1.8;color:var(--ink-2)">${esc(c.contact_person)}<br>${esc(c.email)}<br><span class="num">${esc(c.phone)}</span><br>Credit limit <b class="num">${money(c.credit_limit, 0)}</b></div>`;
    $("#cpanel").onclick = async (e) => {
      const b = e.target.closest("[data-pay]"); if (!b) return;
      b.disabled = true; b.innerHTML = `<span class="spin"></span>`;
      try { await api(`/api/ui/customers/${c.id}/payments`, { method: "POST", body: JSON.stringify({ invoice_number: b.dataset.pay }) }); toast(`Payment recorded for ${esc(b.dataset.pay)}`); drawThread(); }
      catch (err) { toast(err.message, "err"); b.disabled = false; }
    };
  };
  drawList(); await drawThread();
  $("#cs").oninput = (e) => { convoSearch = e.target.value; drawList(); };
  $("#clist").onclick = (e) => { const it = e.target.closest(".convo"); if (!it) return; selCustomer = +it.dataset.id; drawList(); drawThread(); };
}

// ------------------------------------------------------------------ SIMULATE
const EXAMPLES = ["We will pay next Sunday, sorry for the delay.", "Can we pay this in 3 monthly instalments?", "We already transferred the amount yesterday.",
  "The invoice amount is wrong, we never received the second delivery.", "سنحول المبلغ نهاية الشهر إن شاء الله", "نطلب تقسيط المبلغ على 3 أشهر", "الفاتورة غير صحيحة، لم نستلم البضاعة"];
async function renderSimulate(view, args) {
  const people = await api("/api/ui/customers");
  const pre = args && args[0] ? +args[0] : people[0]?.id;
  view.innerHTML = `<div class="page"><div class="page-head"><div><div class="eyebrow">Webhook simulator</div><h1>Simulate a customer reply</h1>
      <p>Exactly what happens when a real customer answers on WhatsApp.</p></div></div>
    <div class="grid g-main"><div class="card card-pad">
      <label style="font-weight:600;font-size:13px">From customer</label>
      <select class="field" id="scust" style="margin:8px 0 16px">${people.map((p) => `<option value="${p.id}" ${p.id === pre ? "selected" : ""}>${esc(p.name)} · ${esc(p.language.toUpperCase())}</option>`).join("")}</select>
      <label style="font-weight:600;font-size:13px">Try an example</label>
      <div class="ex-chips">${EXAMPLES.map((e, i) => `<button class="ex ${isAr(e) ? "rtl" : ""}" data-i="${i}">${esc(e)}</button>`).join("")}</div>
      <textarea class="field" id="stext" rows="4" placeholder="Type the customer's message…">${esc(EXAMPLES[5])}</textarea>
      <div style="display:flex;justify-content:flex-end;margin-top:14px"><button class="btn btn-primary" id="ssend">${ic("send", 15)} Send as customer</button></div></div>
      <div class="card" id="sresult"><div class="empty" style="padding:60px 24px">${ic("flask", 30)}The agents' reaction will appear here.</div></div></div></div>`;
  const ta = $("#stext");
  const syncDir = () => { const ar = isAr(ta.value); ta.dir = ar ? "rtl" : "ltr"; ta.classList.toggle("rtl", ar); };
  syncDir(); ta.oninput = syncDir;
  view.querySelectorAll(".ex").forEach((b) => (b.onclick = () => { ta.value = EXAMPLES[+b.dataset.i]; syncDir(); ta.focus(); }));
  $("#ssend").onclick = async () => {
    const btn = $("#ssend"); btn.disabled = true; btn.innerHTML = `<span class="spin"></span> Agents thinking…`;
    try {
      const r = await api("/simulate/inbound", { method: "POST", body: JSON.stringify({ customer_id: +$("#scust").value, text: ta.value }) });
      const steps = r.steps.filter((s) => !s.startsWith("supervisor"));
      const outcome = r.outcome === "pending_approval" ? ["shield", "Waiting for your approval", "hot"] : r.outcome === "sent" ? ["send", "Reply sent automatically", ""] : ["activity", humanize(r.outcome), ""];
      $("#sresult").innerHTML = `<div class="card-head"><div><h3>What the agents did</h3><div class="sub">${steps.length} steps through the graph</div></div></div>
        <div style="padding:16px 22px 22px"><div class="pipeline">${steps.map((s, i) => `${i ? `<span class="link" style="animation-delay:${i * 0.12 - 0.06}s"></span>` : ""}<span class="step ${s.startsWith("human") ? "hot" : ""}" style="animation-delay:${i * 0.12}s"><i>${ic("check", 11, 3)}</i>${esc(s.split(":")[0])}</span>`).join("")}</div>
        <div style="display:flex;gap:10px;margin:18px 0;flex-wrap:wrap"><span class="pill p-forest" style="height:28px;font-size:12.5px">intent · ${esc(humanize(r.intent?.intent))}</span>
          ${r.intent?.promised_date ? `<span class="pill p-muted" style="height:28px;font-size:12.5px">${ic("calendar", 12)} ${fmtDate(r.intent.promised_date)}</span>` : ""}
          <span class="pill ${outcome[2] ? "t-high" : "t-low"}" style="height:28px;font-size:12.5px">${ic(outcome[0], 12)} ${esc(outcome[1])}</span></div>
        ${r.plan ? `<table class="mini-table">${r.plan.installments.map((x) => `<tr><td>Instalment ${x.no}</td><td>${fmtDate(x.due)}</td><td class="num"><b>${money(x.amount)}</b></td></tr>`).join("")}</table>` : ""}
        <div style="display:flex;gap:10px">${r.outcome === "pending_approval" ? `<a class="btn btn-primary btn-sm" href="#/approvals">Review approval</a>` : ""}<a class="btn btn-ghost btn-sm" href="#/inbox/${$("#scust").value}">Open conversation</a></div></div>`;
      await refreshPending();
    } catch (e) { toast(e.message, "err"); }
    btn.disabled = false; btn.innerHTML = `${ic("send", 15)} Send as customer`;
  };
}

// ------------------------------------------------------------------ ACTIVITY
async function renderActivity(view) {
  const rows = await api("/audit?limit=120");
  const names = Object.fromEntries((await api("/api/ui/customers")).map((c) => [c.id, c.name]));
  view.innerHTML = `<div class="page"><div class="page-head"><div><div class="eyebrow">Audit trail</div><h1>Activity</h1><p>Every agent decision and human action, newest first.</p></div></div>
    <div class="card"><div class="timeline">${rows.length ? rows.map((a) => actRow({ ...a, customer: names[a.customer_id] })).join("") : `<div class="empty">${ic("activity", 26)}No activity yet.</div>`}</div></div></div>`;
}

// ------------------------------------------------------------------ boot
async function boot() {
  CFG = await api("/api/ui/config");
  CUR = CFG.currency;
  API_KEY = CFG.dev_api_key || (() => { try { return sessionStorage.getItem("apikey"); } catch (e) { return null; } })();
  $("#brand-company").textContent = `${CFG.company} · ${CFG.currency}`;
  $("#brand-mark").textContent = initials(CFG.company);
  $("#collapse").innerHTML = ic("chevron", 16, 2);
  $("#menu").innerHTML = ic("menu");
  $("#refresh").innerHTML = ic("refresh");
  $("#run").innerHTML = `${ic("play", 15)} Run collection cycle`;
  setTheme(document.documentElement.dataset.theme || "light");
  setMini(store.get("sidebar-mini", "0") === "1");
  renderIntegrations();

  $("#collapse").onclick = () => setMini(!$("#shell").classList.contains("mini"));
  $("#menu").onclick = () => $("#shell").classList.toggle("mobile-open");
  $("#theme").onclick = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  $("#refresh").onclick = () => { refreshPending(); route(); };
  $("#run").onclick = runCycle;
  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, textarea, select")) return;
    if (e.key === "[") setMini(!$("#shell").classList.contains("mini"));
  });
  window.addEventListener("scroll", () => $("#topbar").classList.toggle("scrolled", window.scrollY > 4), { passive: true });
  window.addEventListener("hashchange", route);
  await refreshPending();
  route();
}
boot().catch((e) => { document.getElementById("view").innerHTML = `<div class="page"><div class="card empty">Cannot reach the API: ${esc(e.message)}</div></div>`; });
