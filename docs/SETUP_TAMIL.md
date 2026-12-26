# தமிழில் செட்டப் வழிகாட்டி

## 1. லோக்கலா ஓட்ட (கீஸ் இல்லாமலே ஓடும்)

```bash
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env            # Mac/Linux: cp .env.example .env
python -m app.db.seed --reset
uvicorn app.api.main:app
```

பிரவுசர்ல http://localhost:8000 திறங்க. மேல வலது பக்கம் இருக்கிற **Run collection cycle** அழுத்துங்க. அப்புறம் இடது மெனுவுல **Approvals**-ல அப்ரூவ் பண்ணுங்க. **Simulate reply**-ல அரபிக், இங்கிலீஷ் ரிப்ளை அனுப்பிப் பாருங்க. இடது மெனுவை மூடவும் திறக்கவும் அதுல இருக்கிற `‹` பட்டனை அழுத்துங்க, இல்லன்னா கீபோர்டுல `[` அழுத்துங்க. 🌙 பட்டன் dark mode-ஐ ஆன் பண்ணும்.

## 2. கீஸ் போடும் வரிசை (ஒவ்வொண்ணா)

1. `GROQ_API_KEY`: console.groq.com. இது போட்டதும் மெசேஜ்களை LLM எழுதும்.
2. `GOOGLE_API_KEY`: aistudio.google.com. Groq ஃபெயில் ஆனா இது ஃபால்பேக்.
3. `LANGSMITH_TRACING=true` + `LANGSMITH_API_KEY`: ஒவ்வொரு ஏஜென்ட் ஸ்டெப்பும் ட்ரேஸ்ல தெரியும்.
4. `DATABASE_URL`: Supabase அல்லது Neon (ஃப்ரீ). `vector` எக்ஸ்டென்ஷனை ஆன் பண்ணுங்க.
5. Odoo: `ODOO_MODE=live` + `ODOO_URL` + `ODOO_API_KEY` (`docs/ODOO.md` பாருங்க).
6. WhatsApp: `WHATSAPP_MODE=live` + token, phone number id. Webhook URL: `https://உங்க-api/webhooks/whatsapp`
7. Email: `EMAIL_MODE=live` + Gmail App Password.

ஒவ்வொரு கீ போட்ட பிறகும் `pytest` ஓட்டி எல்லாம் பாஸ் ஆகுதான்னு பாருங்க.

**`.env` ஃபைலை GitHub-ல போடவே கூடாது.** அது `.gitignore`-ல ஏற்கனவே இருக்கு.

## 3. இன்டர்வியூக்கு புரிஞ்சுக்க வேண்டியவை

- `app/agents/graph.py`: LangGraph எப்படி இணைக்கப்பட்டிருக்கு, interrupt எப்படி வேலை செய்யுது
- `app/agents/supervisor.py`: எப்போ மனுஷன் அப்ரூவல் வேணும்னு எப்படி முடிவு பண்ணுது
- `app/agents/guardrails.py`: தப்பான தொகை, மிரட்டல் வார்த்தை எப்படி பிடிக்குது
- `app/mcp_servers/`: MCP சர்வர் எப்படி கட்டுறது
- `app/rag/`: PDF → chunks → embeddings → pgvector தேடல்

## 4. ரெஸ்யூம் பாயின்ட்ஸ் (உதாரணம்)

- Built a LangGraph multi-agent collections system (supervisor + 4 agents) with human-in-the-loop approvals, checkpointed on Postgres.
- Integrated Odoo Community 19 (JSON-2 API) and Zoho Books behind one ERP MCP interface; WhatsApp Cloud API and SMTP as MCP servers. Bilingual EN/AR outreach with guardrails for amount accuracy and tone.
- Customer-scoped RAG over contract PDFs with pgvector (HNSW) and cited payment terms.
- 66 automated tests on SQLite + Postgres in GitHub Actions CI, LangSmith tracing and evals, Dockerised 9-service stack.
