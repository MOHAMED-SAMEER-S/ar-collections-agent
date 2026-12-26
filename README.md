<p align="center">
  <img src="docs/assets/banner.png" alt="AI Collections Agent" width="100%">
</p>

<p align="center">
  <a href="https://github.com/MOHAMED-SAMEER-S/ar-collections-agent/actions/workflows/ci.yml"><img src="https://github.com/MOHAMED-SAMEER-S/ar-collections-agent/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-2D493B?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/LangGraph-multi--agent-FF7F50" alt="LangGraph">
  <img src="https://img.shields.io/badge/MCP-3%20servers-2D493B" alt="MCP">
  <img src="https://img.shields.io/badge/Odoo-Community%2019-714B67?logo=odoo&logoColor=white" alt="Odoo">
  <img src="https://img.shields.io/badge/PostgreSQL-pgvector-2D493B?logo=postgresql&logoColor=white" alt="pgvector">
  <img src="https://img.shields.io/badge/tests-67%20passing-FF7F50" alt="tests">
  <img src="https://img.shields.io/badge/docker-compose-2D493B?logo=docker&logoColor=white" alt="Docker">
  <img src="https://img.shields.io/badge/license-MIT-7A9A86" alt="MIT">
</p>

<p align="center">
  <b>A multi-agent system that collects overdue invoices for GCC companies:</b><br>
  WhatsApp &amp; email · English &amp; Arabic · contract-aware · a manager approves anything risky.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#agents">Agents</a> ·
  <a href="#go-live">Go live</a> ·
  <a href="#tests">Tests</a>
</p>

---

## 🎬 Demo

<p align="center">
  <img src="docs/assets/demo.gif" alt="Dashboard demo: run collection cycle, approve a pre-legal notice, Arabic payment-plan reply" width="100%">
</p>

<sub>Run the daily cycle (live agent stepper) → risky cases stop for approval → a manager approves → an Arabic customer asks for instalments → the agent builds a 3-month plan → dark mode and a collapsible sidebar.</sub>

## 💡 Why this exists

Finance teams in Bahrain and the wider GCC still chase late payers by hand. Someone exports overdue invoices, checks each contract for terms, writes WhatsApp messages one by one (half the customers prefer Arabic), tracks who promised to pay when, and escalates when it gets serious. It's slow, inconsistent, and cash gets stuck.

This system automates that loop end to end and keeps a human in charge of the decisions that matter.

<table>
<tr>
<td width="33%" valign="top"><h3>🧭 Supervisor + 4 agents</h3>Risk scoring, contract RAG, bilingual outreach and guardrails, coordinated by a deterministic LangGraph supervisor.</td>
<td width="33%" valign="top"><h3>🙋 Human-in-the-loop</h3>Pre-legal notices, high-value accounts, payment plans and disputes pause on <code>interrupt()</code> until a manager approves, edits or rejects.</td>
<td width="33%" valign="top"><h3>🛡️ Guardrails</h3>Every amount must match the invoice data (Arabic digits too). No threats, no other customers' names, right language.</td>
</tr>
<tr>
<td valign="top"><h3>🔌 MCP tools</h3>Odoo Community (or Zoho Books), WhatsApp Cloud API and SMTP as MCP servers, in-process or over streamable HTTP.</td>
<td valign="top"><h3>📄 Contract RAG</h3>Customer-scoped pgvector search over contract PDFs. Payment terms come back with clause and page citations.</td>
<td valign="top"><h3>🧪 Production basics</h3>67 tests on SQLite + Postgres, evals, LangSmith tracing, Celery jobs, Docker Compose, GitHub Actions CI.</td>
</tr>
</table>

<a id="architecture"></a>

## 🏗️ Architecture

<p align="center"><img src="docs/assets/architecture.png" alt="Architecture" width="100%"></p>

<details>
<summary><b>LangGraph state machine (as compiled)</b></summary>

```mermaid
graph TD;
  __start__ --> supervisor;
  supervisor -.-> risk;   risk --> supervisor;
  supervisor -.-> contract;   contract --> supervisor;
  supervisor -.-> outreach;   outreach --> supervisor;
  supervisor -.-> guardrails; guardrails --> supervisor;
  supervisor -.-> human_approval; human_approval --> supervisor;
  supervisor -.-> dispatch;   dispatch --> __end__;
  supervisor -.-> __end__;
```
</details>

## 📸 Screenshots

| Overview & KPIs | Risk queue |
|---|---|
| ![overview](docs/screenshots/01_overview.png) | ![queue](docs/screenshots/02_queue.png) |
| **Approvals inbox (human-in-the-loop)** | **Bilingual conversations (Arabic RTL)** |
| ![approvals](docs/screenshots/03_approvals.png) | ![conversations](docs/screenshots/04_conversations.png) |
| **Activity / audit trail** | **Dark mode** |
| ![activity](docs/screenshots/05_activity.png) | ![dark](docs/screenshots/07_dark.png) |

**Odoo Community 19: every agent action lands in the invoice's chatter**

![odoo](docs/screenshots/06_odoo_chatter.png)

<a id="agents"></a>

## 🤖 What each agent does

| Agent | Responsibility | Tools |
|---|---|---|
| **Risk** | Pulls the customer's AR position from the ERP (Odoo or Zoho). Scores risk 0–100 from four explainable factors: oldest days overdue (40), credit-limit utilisation (20), historical lateness (20), broken promises (20). Picks escalation stage 1 friendly → 2 firm → 3 final → 4 pre-legal. | `erp.get_customer_account`, `erp.list_overdue_invoices` |
| **Contract** | Customer-scoped RAG over the signed contract PDF. Extracts net days, late fee %, credit limit, dispute window. Every term carries a clause/page citation. The LLM extraction is validated against verbatim regex matches. | pgvector `<=>` + HNSW index |
| **Outreach** | Drafts reminders in the customer's language and channel. For replies, it classifies intent (`will_pay / payment_plan / already_paid / dispute / other`), extracts promised dates (EN + AR, GCC `dd/mm` format) and builds instalment plans that sum exactly to the fils. | Groq/Gemini (optional), bilingual templates |
| **Supervisor** | Deterministic state machine that routes between agents and applies the approval policy. The LLM never decides whether a money action needs a human. | policy in `.env` |
| **Guardrails** | Runs on every outgoing message: each amount must exist in the invoice data (Arabic-Indic digits included), no threatening language (EN/AR), no other customer's name, correct language, WhatsApp length limit. A failed LLM draft is auto-replaced by the verified template and sent to a human. | — |
| **Human approval** | `interrupt()` pauses the graph. The run is checkpointed, so it survives restarts. A manager approves, edits or rejects from the dashboard or API. Edited text is re-checked by the guardrails. | Approvals inbox |
| **Dispatch** | Sends via WhatsApp or email, logs the message, records promises to pay, writes notes to the invoice's Odoo chatter and marks disputes. | `whatsapp.send_text`, `email.send_email`, `erp.add_invoice_comment` |

**Needs a human when:** stage-4 pre-legal notice · outstanding > 5,000 BHD · payment plan > 2,000 BHD or > 3 instalments · customer disputes · legal wording in a lower-stage draft · LLM draft failed guardrails. All thresholds can be changed in `.env`.

## 🧰 Tech stack (all free tiers)

| Layer | Choice |
|---|---|
| Agents | LangGraph 1.x, LangChain core, checkpointing (SQLite locally / Postgres in prod) |
| LLM | Groq (primary) → Gemini (fallback) → deterministic rules (no key) |
| ERP | **Odoo Community 19** via JSON-2 API (default) or Zoho Books, both behind the same MCP tools |
| Tools | MCP 2.x servers (`MCPServer`): in-process, or streamable HTTP in Docker |
| Data / RAG | PostgreSQL + pgvector (HNSW, cosine), SQLAlchemy 2. Embeddings: offline hash or Gemini |
| API | FastAPI (REST + WhatsApp webhook, API-key auth) |
| Jobs | Celery + Redis (daily run Sun–Thu, broken-promise checker) |
| UI | Web app served by FastAPI at `/` (vanilla JS + CSS, no build step): animated KPIs and charts, risk queue, approvals inbox, WhatsApp-style RTL conversations, reply simulator, audit trail, dark mode, collapsible sidebar. Streamlit version kept in `app/dashboard/` |
| Quality | pytest (67 tests, SQLite + Postgres matrix), ruff, eval suite, LangSmith experiments |
| Deploy | Docker Compose (9 services), GitHub Actions CI, Render blueprint, free scheduled trigger |

<a id="quick-start"></a>

## 🚀 Quick start (local, 5 minutes)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # works as-is in mock mode

python -m app.db.seed --reset                          # 20 customers, 50 invoices, 20 contract PDFs
uvicorn app.api.main:app --reload                      # dashboard http://localhost:8000 · API docs /docs
```

In the dashboard, click **Run collection cycle**, open **Approvals** to approve the pre-legal notices, then use **Simulate reply** to send replies such as `نطلب تقسيط المبلغ على 3 أشهر` and watch the plan get built and routed for approval.

### Full stack with Docker

```bash
cp .env.example .env
docker compose up --build
# Dashboard http://localhost:8000   API docs http://localhost:8000/docs   (classic Streamlit: :8501)
```

Compose runs Postgres + pgvector, Redis, the 3 MCP servers over HTTP, the API, the Celery worker, Celery beat and the dashboard. Add `--profile odoo` to also start a real Odoo Community 19 on port 8069.

<a id="go-live"></a>

## 🔑 Going live: adding your keys

Put keys only in `.env`. It is git-ignored, so never commit it. Switch each integration independently.

| What | Where to get it | `.env` |
|---|---|---|
| Groq LLM | console.groq.com → API Keys | `GROQ_API_KEY` |
| Gemini (fallback LLM + embeddings) | aistudio.google.com → Get API key | `GOOGLE_API_KEY`, optionally `EMBEDDINGS_PROVIDER=gemini` then `python -m app.rag.ingest` |
| LangSmith tracing | smith.langchain.com → Settings → API keys | `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` |
| Postgres | Supabase or Neon free project (enable `vector` extension) | `DATABASE_URL=postgresql+psycopg://...` |
| Odoo Community | `docker compose --profile odoo up -d odoo` → http://localhost:8069 → create DB, install **Invoicing** → Preferences → Account Security → New API Key. Then `python -m scripts.odoo_seed` copies the demo data in. Full guide: [docs/ODOO.md](docs/ODOO.md) | `ERP_BACKEND=odoo`, `ODOO_MODE=live`, `ODOO_URL`, `ODOO_API_KEY` |
| Zoho Books (alternative) | api-console.zoho.com → Self Client → scope `ZohoBooks.fullaccess.all` → generate refresh token; org id from Books settings | `ERP_BACKEND=zoho`, `ZOHO_MODE=live`, `ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`, `ZOHO_REFRESH_TOKEN`, `ZOHO_ORGANIZATION_ID` (use your data-centre domain, e.g. `zoho.sa`/`zoho.in`) |
| WhatsApp | developers.facebook.com → WhatsApp → test number + token. Add your phone as a verified recipient. Webhook: `https://<api>/webhooks/whatsapp` | `WHATSAPP_MODE=live`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_TEST_RECIPIENT` |
| Email | Gmail → 2-Step Verification ON → App passwords | `EMAIL_MODE=live`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`, `EMAIL_TEST_RECIPIENT` |

**Safety first.** The demo customers have made-up numbers and addresses. In live mode every WhatsApp and email is redirected to `WHATSAPP_TEST_RECIPIENT` / `EMAIL_TEST_RECIPIENT` (with a `[to: …]` header). Live sending to real customers is refused unless `ENVIRONMENT=prod`. Replies from your test phone are matched to the customer you last messaged.

**Check before you switch on:**

```bash
python -m scripts.check_connections          # read-only: LLM answers, Meta token valid, SMTP login ok
python -m scripts.check_connections --send   # also sends one test WhatsApp + one test email to you
```

> **WhatsApp 24-hour rule:** Meta only allows free-form text to someone who messaged your number in the last 24 h (error 131047). The agent then sends the approved `WHATSAPP_FALLBACK_TEMPLATE` (`hello_world` on test numbers) so the customer can reply and open the window. For production, create your own reminder template and use `whatsapp.send_template`.

Step-by-step guide (Tamil + English): [docs/GO_LIVE.md](docs/GO_LIVE.md)

### Deploy free on Render

1. Push to GitHub and create a free Postgres on Supabase/Neon.
2. Render → New → Blueprint → pick the repo (`render.yaml` creates the API + dashboard).
3. Set `DATABASE_URL` and your keys in the Render dashboard.
4. In GitHub repo secrets set `API_URL` and `API_KEY`. `.github/workflows/daily-run.yml` triggers the daily run for free, so no paid background worker is needed.

## 🌐 API

<details>
<summary><b>Endpoints</b></summary>

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | modes + LLM status |
| GET | `/queue` | customers ranked by risk |
| POST | `/runs/collection` | run the daily cycle (`{"limit": 10, "async": true}` queues on Celery) |
| POST | `/runs/customer/{id}` | run one customer's case |
| GET | `/approvals` | pending human approvals |
| POST | `/approvals/{id}/decision` | `{"action": "approve" \| "edit" \| "reject", "body": "..."}` resumes the graph |
| GET | `/customers/{id}/conversation` | full message history |
| GET | `/kpis` · `/audit` | metrics and audit trail |
| POST | `/simulate/inbound` | pretend a customer replied |
| GET/POST | `/webhooks/whatsapp` | Meta verification + inbound messages |

Write endpoints need the `X-API-Key` header.

</details>

<a id="tests"></a>

## ✅ Testing & evaluation

```bash
pytest                                   # 67 tests: risk, guardrails, intents (EN/AR), RAG, graph, API, web UI, MCP, Odoo, live-mode safety
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/db pytest   # same suite on Postgres + pgvector
python -m evals.run_evals                # intent accuracy, date/instalment extraction, draft guardrail pass-rate
python -m evals.run_evals --langsmith    # upload dataset + experiment to LangSmith
```

The tests cover: pre-legal notices never auto-send · a human's edited text is re-checked (a wrong amount gets blocked) · a dispute beats a promise in the same sentence · a bad LLM draft is auto-replaced and escalated · plans sum exactly to the fils · RAG never returns another customer's contract · the webhook-to-reply flow works end to end.

CI (`.github/workflows/ci.yml`) runs ruff, the full suite on **SQLite and Postgres + pgvector**, the evals and a Docker build.

> The eval set (`evals/dataset.jsonl`) is a 26-example seed set (EN + AR). The rule baseline scores 100 % on it. Add real customer replies to make the numbers meaningful, then compare rules vs. LLM in LangSmith.

## 📈 Demo results (seeded data)

One collection cycle on the demo portfolio (20 customers, 33 overdue invoices, BHD 59k overdue):

- 20 cases processed in seconds. 14 reminders auto-sent, and all 6 risky cases (3 pre-legal, 3 high-value) held for approval.
- 94 % of outbound messages sent without a human. Every pre-legal notice was approved by a person.
- Customer replies understood in both languages: promises to pay logged with dates, instalment plans built, disputes paused on the invoice and routed to finance.
- DSO and overdue balance tracked against a baseline snapshot on the dashboard.

*These are simulated numbers that show the mechanics. Run it on real ERP data to measure actual DSO impact.*

## 🗂️ Project structure

<details>
<summary><b>Folder layout</b></summary>

```
app/
  agents/        graph.py (LangGraph), supervisor.py, risk.py, contract.py, outreach.py,
                 intent.py, guardrails.py, templates.py (EN/AR), state.py
  mcp_servers/   odoo_server.py (JSON-2 API), zoho_server.py, ledger.py, whatsapp_server.py, email_server.py, client.py
  rag/           embeddings.py, ingest.py (PDF → clauses), retriever.py (pgvector / python)
  llm/           client.py (Groq → Gemini → None, structured output)
  db/            models.py, session.py, seed.py
  services/      runs.py (cycle, replies, approvals), kpis.py, audit.py
  api/           main.py (FastAPI)
  worker/        celery_app.py, tasks.py
  web/           index.html, app.css, app.js (dashboard, served at /)
  dashboard/     streamlit_app.py (classic Streamlit dashboard)
evals/  tests/  scripts/  docs/  .github/workflows/
```

</details>

## 🧠 Design decisions

- **Deterministic supervisor, LLM inside agents.** Language work (drafting, classifying, extracting) benefits from an LLM. Deciding whether a 6,000 BHD pre-legal notice needs a human should be auditable code, not a prompt.
- **Graceful degradation.** Every LLM call has a deterministic fallback, so the system (and CI) runs with zero keys, and a Groq outage falls back to Gemini, then to templates.
- **Money is Decimal with 3 decimals.** BHD has fils. Instalments absorb rounding in the last payment. Guardrails compare exact values.
- **Checkpointed interrupts.** Approvals can wait hours. The LangGraph state lives in Postgres, so a deploy or restart doesn't lose a paused case.
- **Customer-scoped retrieval.** Every vector query filters by `customer_id`, and a guardrail also blocks other customers' names, which gives two independent layers against data leakage.
- **One store for agents, any ERP.** The ERP MCP server (Odoo or Zoho, same tool names) syncs the ERP into a local mirror, so agents read one consistent source and every write is audited. Swapping ERPs is one setting: `ERP_BACKEND`.
- **Odoo through its own wizards.** Payments go through Odoo's Register Payment wizard and notes through chatter, so journals and reconciliation stay correct. Tested end to end against a real Odoo 19 database: 20 partners, 50 invoices, 22 payments, all BHD amounts matching to the fils.

## 🛣️ Roadmap

- Alembic migrations (tables are created with `create_all` today)
- Dashboard login (SSO) and multi-tenant organisations
- Payment-link generation (BenefitPay / Tap) inside messages
- WhatsApp template management + delivery/read receipts into KPIs
- Larger labelled Arabic eval set and an LLM-as-judge tone evaluator

## 📄 License

MIT, see [LICENSE](LICENSE). Demo data and contracts are fictional.

<p align="center"><sub>Built by <a href="https://github.com/MOHAMED-SAMEER-S">Mohamed Sameer S</a> · Bahrain</sub></p>
