"""Central configuration, loaded from environment variables / .env.

Every external integration has a `*_MODE` switch:
    mock -> works fully offline with the local database (default, used in tests & demo)
    live -> talks to the real API using the keys you put in .env
"""
from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---------------------------------------------------------------
    app_name: str = "AI Collections Agent"
    environment: Literal["dev", "test", "prod"] = "dev"
    api_key: str = "change-me"  # sent as X-API-Key for write endpoints
    company_name: str = "Gulf Supplies W.L.L."
    company_iban_note: str = "Bank transfer to NBB, IBAN on invoice"
    currency: str = "BHD"
    vat_rate: Decimal = Decimal("0.10")  # Bahrain standard VAT rate
    timezone: str = "Asia/Bahrain"

    # --- Database ------------------------------------------------------------
    # SQLite for local dev/tests; Postgres + pgvector in Docker / production.
    database_url: str = f"sqlite:///{ROOT_DIR / 'data' / 'collections.db'}"
    checkpoint_db_path: str = str(ROOT_DIR / "data" / "checkpoints.db")

    # --- LLM -----------------------------------------------------------------
    # If no key is set the agents fall back to deterministic rules/templates,
    # so the whole system still runs end to end.
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"  # llama-3.3-70b was retired on Groq free tier (Aug 2026)
    google_api_key: str | None = Field(None, validation_alias=AliasChoices("GOOGLE_API_KEY", "GEMINI_API_KEY"))
    gemini_model: str = "gemini-3.8-flash"
    llm_temperature: float = 0.2

    # --- Embeddings / RAG ----------------------------------------------------
    embeddings_provider: Literal["hash", "gemini"] = "hash"
    gemini_embedding_model: str = "models/gemini-embedding-001"
    embedding_dim: int = 768
    rag_top_k: int = 4

    # --- Observability -------------------------------------------------------
    langsmith_tracing: bool = False
    langsmith_api_key: str | None = None
    langsmith_project: str = "ar-collections-agent"

    # --- MCP -----------------------------------------------------------------
    # inprocess: agents call the MCP servers in the same process (simple, used in tests)
    # http: agents call separately running MCP servers over streamable HTTP (docker-compose)
    mcp_transport: Literal["inprocess", "http"] = "inprocess"
    erp_mcp_url: str = "http://localhost:8101/mcp"
    whatsapp_mcp_url: str = "http://localhost:8102/mcp"
    email_mcp_url: str = "http://localhost:8103/mcp"

    # --- ERP: which accounting system the agents read invoices from ----------
    # odoo (Odoo Community 19+, free & open source) or zoho (Zoho Books). Each has mock|live.
    erp_backend: Literal["odoo", "zoho"] = "odoo"

    # --- Odoo Community (JSON-2 external API, Odoo 19+) -------------------------
    odoo_mode: Literal["mock", "live"] = "mock"
    odoo_url: str = "http://localhost:8069"
    odoo_db: str | None = None            # only needed if the server hosts several databases
    odoo_api_key: str | None = None       # Odoo > Preferences > Account Security > New API Key
    odoo_vat_tax_name: str = "VAT 10%"    # sale tax used when pushing demo invoices into Odoo

    # --- Zoho Books ----------------------------------------------------------
    zoho_mode: Literal["mock", "live"] = "mock"
    zoho_client_id: str | None = None
    zoho_client_secret: str | None = None
    zoho_refresh_token: str | None = None
    zoho_organization_id: str | None = None
    zoho_accounts_domain: str = "https://accounts.zoho.com"
    zoho_api_domain: str = "https://www.zohoapis.com"

    # --- WhatsApp Cloud API --------------------------------------------------
    whatsapp_mode: Literal["mock", "live"] = "mock"
    whatsapp_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_verify_token: str = "verify-me"
    whatsapp_api_version: str = "v26.0"
    # SAFETY: while testing, every live WhatsApp message goes to THIS number instead of the customer's.
    # Required in live mode unless ENVIRONMENT=prod (the demo customers have made-up numbers).
    whatsapp_test_recipient: str | None = None
    # Meta blocks free text to a number that hasn't messaged you in 24h (error 131047). In that case the
    # approved template below is sent instead. Test numbers come with "hello_world" pre-approved.
    whatsapp_fallback_template: str | None = "hello_world"
    whatsapp_template_language: str = "en_US"

    # --- Email ---------------------------------------------------------------
    email_mode: Literal["mock", "live"] = "mock"
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    email_from: str = "accounts@example.com"
    # SAFETY: while testing, every live email goes to this address. Required unless ENVIRONMENT=prod.
    email_test_recipient: str | None = None

    # --- Celery / Redis ------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"
    collection_run_hour: int = 9  # local time, daily

    # --- Collections policy (supervisor rules) -------------------------------
    high_value_threshold: Decimal = Decimal("5000")       # BHD outstanding -> approval
    plan_approval_threshold: Decimal = Decimal("2000")    # BHD payment-plan total -> approval
    max_auto_installments: int = 3
    max_plan_months: int = 3
    min_days_between_contacts: int = 3


@lru_cache
def get_settings() -> Settings:
    return Settings()
