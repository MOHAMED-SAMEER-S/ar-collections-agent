# AI Collections Agent

**A multi-agent accounts-receivable system that chases overdue invoices for GCC companies: in English and Arabic, over WhatsApp and email, with a human approval step for anything risky.**

Built with LangGraph (supervisor + 4 agents), MCP servers for Zoho Books / WhatsApp / Email, RAG over customer contracts (pgvector), human-in-the-loop interrupts, guardrails, LangSmith tracing + evals, FastAPI, Celery, Streamlit, Docker and GitHub Actions.

> Runs fully offline out of the box (mock integrations, rule-based fallbacks, no API keys). Add keys in `.env` to switch each integration to live.

---

## The problem

Finance teams in Bahrain and the wider GCC still chase late payers by hand. Someone exports overdue invoices, checks each contract for payment terms, writes WhatsApp messages one by one (half the customers prefer Arabic), keeps track of who promised to pay when, and escalates to a manager when it gets serious. It's slow and inconsistent, and cash gets stuck.

This system automates that work end to end. It keeps a human in charge of the decisions that matter: legal-tone notices, payment plans, disputes and high-value accounts.

## Screenshots

| Overview & KPIs | Risk queue |
|---|---|
| ![overview](docs/screenshots/01_overview.png) | ![queue](docs/screenshots/02_queue.png) |
| **Approvals inbox (human-in-the-loop)** | **Bilingual conversations (Arabic RTL)** |
| ![approvals](docs/screenshots/03_approvals.png) | ![conversations](docs/screenshots/04_conversations.png) |

## Architecture

```mermaid
flowchart LR
    subgraph Triggers
        B[Celery beat<br/>daily 09:00 Sun-Thu]
        W[WhatsApp webhook<br/>customer replies]
        D[Streamlit dashboard]
    end

    subgraph API["FastAPI"]
        R[/runs/collection/]
        A[/approvals/]
        H[/webhooks/whatsapp/]
    end

    subgraph Graph["LangGraph (checkpointed)"]
        S{{Supervisor<br/>routing + approval policy}}
        RK[Risk Agent<br/>0-100 score, stage]
        CT[Contract Agent<br/>RAG + citations]
        OR[Outreach Agent<br/>draft / classify reply / plan]
        GR[Guardrails<br/>amounts, tone, leakage, language]
        HA[[Human approval<br/>interrupt]]
        DP[Dispatch]
    end

    subgraph MCP["MCP servers"]
        Z[(zoho-books)]
        WA[(whatsapp)]
        EM[(email)]
    end

    PG[(Postgres + pgvector<br/>data, vectors, checkpoints)]
    LLM[Groq → Gemini<br/>→ rule fallback]
    LS[LangSmith]

    B --> R --> S
    W --> H --> S
    D --> A --> HA
    S --> RK --> S
    S --> CT --> S
    S --> OR --> S
    S --> GR --> S
    S --> HA --> S
    S --> DP
    RK --> Z
    DP --> WA & EM & Z
    CT --> PG
    OR -.-> LLM
    Graph -.traces.-> LS
    Graph --> PG
```

The agent graph as compiled by LangGraph (`make graph`):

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

## What each agent does

| Agent | Responsibility | Tools |
|---|---|---|
| **Risk** | Pulls the customer's AR position from Zoho. Scores risk 0–100 from four explainable factors: oldest days overdue (40), credit-limit utilisation (20), historical lateness (20), broken promises (20). Picks escalation stage 1 friendly → 2 firm → 3 final → 4 pre-legal. | `zoho.get_customer_account`, `zoho.list_overdue_invoices` |
| **Contract** | Customer-scoped RAG over the signed contract PDF. Extracts net days, late fee %, credit limit, dispute window. Every term carries a clause/page citation. The LLM extraction is validated against verbatim regex matches. | pgvector `<=>` + HNSW index |
| **Outreach** | Drafts reminders in the customer's language and channel. For replies, it classifies intent (`will_pay / payment_plan / already_paid / dispute / other`), extracts promised dates (EN + AR, GCC `dd/mm` format) and builds instalment plans that sum exactly to the fils. | Groq/Gemini (optional), bilingual templates |
| **Supervisor** | Deterministic state machine that routes between agents and applies the approval policy. The LLM never decides whether a money action needs a human. | policy in `.env` |
| **Guardrails** | Runs on every outgoing message: each amount must exist in the invoice data (Arabic-Indic digits included), no threatening language (EN/AR), no other customer's name, correct language, WhatsApp length limit. A failed LLM draft is auto-replaced by the verified template and sent to a human. | — |
| **Human approval** | `interrupt()` pauses the graph. The run is checkpointed, so it survives restarts. A manager approves, edits or rejects from the dashboard or API. Edited text is re-checked by the guardrails. | Approvals inbox |
| **Dispatch** | Sends via WhatsApp or email, logs the message, records promises to pay, writes comments back to Zoho invoices and marks disputes. | `whatsapp.send_text`, `email.send_email`, `zoho.add_invoice_comment` |

**Needs a human when:** stage-4 pre-legal notice · outstanding > 5,000 BHD · payment plan > 2,000 BHD or > 3 instalments · customer disputes · legal wording in a lower-stage draft · LLM draft failed guardrails. All thresholds can be changed in `.env`.

## Tech stack (all free tiers)

| Layer | Choice |
|---|---|
| Agents | LangGraph 1.x, LangChain core, checkpointing (SQLite locally / Postgres in prod) |
| LLM | Groq (primary) → Gemini (fallback) → deterministic rules (no key) |
| Tools | MCP 2.x servers (`MCPServer`): in-process, or streamable HTTP in Docker |
| Data / RAG | PostgreSQL + pgvector (HNSW, cosine), SQLAlchemy 2. Embeddings: offline hash or Gemini |
| API | FastAPI (REST + WhatsApp webhook, API-key auth) |
| Jobs | Celery + Redis (daily run Sun–Thu, broken-promise checker) |
| UI | Streamlit (KPIs, risk queue, approvals inbox, RTL Arabic conversations, simulator) |
| Quality | pytest (56 tests, SQLite + Postgres matrix), ruff, eval suite, LangSmith experiments |
| Deploy | Docker Compose (9 services), GitHub Actions CI, Render blueprint, free scheduled trigger |

## Quick start (local, ~5 minutes)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # works as-is in mock mode

python -m app.db.seed --reset                          # 20 customers, 50 invoices, 20 contract PDFs
streamlit run app/dashboard/streamlit_app.py           # http://localhost:8501
uvicorn app.api.main:app --reload                      # http://localhost:8000/docs (optional)
```

In the dashboard, click **Run collection cycle**, open **Approvals** to approve the pre-legal notices, then use **Simulate customer** to send replies such as `نطلب تقسيط المبلغ على 3 أشهر` and watch the plan get built and routed for approval.

### Full stack with Docker

```bash
cp .env.example .env
docker compose up --build
# API  http://localhost:8000/docs   Dashboard http://localhost:8501
```

Compose runs Postgres + pgvector, Redis, the 3 MCP servers over HTTP, the API, the Celery worker, Celery beat and the dashboard.

## Going live: adding your keys

Put keys only in `.env`. It is git-ignored, so never commit it. Switch each integration independently.

| What | Where to get it | `.env` |
|---|---|---|
| Groq LLM | console.groq.com → API Keys | `GROQ_API_KEY` |
| Gemini (fallback LLM + embeddings) | aistudio.google.com → Get API key | `GOOGLE_API_KEY`, optionally `EMBEDDINGS_PROVIDER=gemini` then `python -m app.rag.ingest` |
| LangSmith tracing | smith.langchain.com → Settings → API keys | `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` |
| Postgres | Supabase or Neon free project (enable `vector` extension) | `DATABASE_URL=postgresql+psycopg://...` |
| Zoho Books | api-console.zoho.com → Self Client → scope `ZohoBooks.fullaccess.all` → generate refresh token; org id from Books settings | `ZOHO_MODE=live`, `ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`, `ZOHO_REFRESH_TOKEN`, `ZOHO_ORGANIZATION_ID` (use your data-centre domain, e.g. `zoho.sa`/`zoho.in`) |
| WhatsApp | developers.facebook.com → WhatsApp → test number + temporary/permanent token. Set webhook to `https://<api>/webhooks/whatsapp` | `WHATSAPP_MODE=live`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN` |
| Email | Gmail → Google Account → App passwords | `EMAIL_MODE=live`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` |

> **WhatsApp note:** Meta only allows free-form text within 24 h of the customer's last message. For first-contact reminders, create an approved template and use the `whatsapp.send_template` MCP tool.

### Deploy free on Render

1. Push to GitHub and create a free Postgres on Supabase/Neon.
2. Render → New → Blueprint → pick the repo (`render.yaml` creates the API + dashboard).
3. Set `DATABASE_URL` and your keys in the Render dashboard.
4. In GitHub repo secrets set `API_URL` and `API_KEY`. `.github/workflows/daily-run.yml` triggers the daily run for free, so no paid background worker is needed.

## API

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

## Testing & evaluation

```bash
pytest                                   # 56 tests: risk, guardrails, intents (EN/AR), RAG, graph, API, MCP
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/db pytest   # same suite on Postgres + pgvector
python -m evals.run_evals                # intent accuracy, date/instalment extraction, draft guardrail pass-rate
python -m evals.run_evals --langsmith    # upload dataset + experiment to LangSmith
```

The tests cover: pre-legal notices never auto-send · a human's edited text is re-checked (a wrong amount gets blocked) · a dispute beats a promise in the same sentence · a bad LLM draft is auto-replaced and escalated · plans sum exactly to the fils · RAG never returns another customer's contract · the webhook-to-reply flow works end to end.

CI (`.github/workflows/ci.yml`) runs ruff, the full suite on **SQLite and Postgres + pgvector**, the evals and a Docker build.

> The eval set (`evals/dataset.jsonl`) is a 26-example seed set (EN + AR). The rule baseline scores 100 % on it. Add real customer replies to make the numbers meaningful, then compare rules vs. LLM in LangSmith.

## Demo results (seeded data)

One collection cycle on the demo portfolio (20 customers, 33 overdue invoices, BHD 59k overdue):

- 20 cases processed in seconds. 14 reminders auto-sent, and all 6 risky cases (3 pre-legal, 3 high-value) held for approval.
- 94 % of outbound messages sent without a human. Every pre-legal notice was approved by a person.
- Customer replies understood in both languages: promises to pay logged with dates, instalment plans built, disputes paused on the invoice and routed to finance.
- DSO and overdue balance tracked against a baseline snapshot on the dashboard.

*These are simulated numbers that show the mechanics. Run it on real Zoho data to measure actual DSO impact.*

## Project structure

```
app/
  agents/        graph.py (LangGraph), supervisor.py, risk.py, contract.py, outreach.py,
                 intent.py, guardrails.py, templates.py (EN/AR), state.py
  mcp_servers/   zoho_server.py, whatsapp_server.py, email_server.py, client.py
  rag/           embeddings.py, ingest.py (PDF → clauses), retriever.py (pgvector / python)
  llm/           client.py (Groq → Gemini → None, structured output)
  db/            models.py, session.py, seed.py
  services/      runs.py (cycle, replies, approvals), kpis.py, audit.py
  api/           main.py (FastAPI)
  worker/        celery_app.py, tasks.py
  dashboard/     streamlit_app.py
evals/  tests/  scripts/  docs/  .github/workflows/
```

## Design decisions

- **Deterministic supervisor, LLM inside agents.** Language work (drafting, classifying, extracting) benefits from an LLM. Deciding whether a 6,000 BHD pre-legal notice needs a human should be auditable code, not a prompt.
- **Graceful degradation.** Every LLM call has a deterministic fallback, so the system (and CI) runs with zero keys, and a Groq outage falls back to Gemini, then to templates.
- **Money is Decimal with 3 decimals.** BHD has fils. Instalments absorb rounding in the last payment. Guardrails compare exact values.
- **Checkpointed interrupts.** Approvals can wait hours. The LangGraph state lives in Postgres, so a deploy or restart doesn't lose a paused case.
- **Customer-scoped retrieval.** Every vector query filters by `customer_id`, and a guardrail also blocks other customers' names, which gives two independent layers against data leakage.
- **One store for agents.** The Zoho MCP server syncs Zoho into the local mirror, so agents read one consistent source and every write is audited.

## Roadmap

- Alembic migrations (tables are created with `create_all` today)
- Dashboard login (Streamlit auth / SSO) and multi-tenant organisations
- Payment-link generation (BenefitPay / Tap) inside messages
- WhatsApp template management + delivery/read receipts into KPIs
- Larger labelled Arabic eval set and an LLM-as-judge tone evaluator

## License

MIT. Demo data and contracts are fictional.
