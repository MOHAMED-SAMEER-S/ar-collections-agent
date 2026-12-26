"""Check every live integration before you switch it on.

    python -m scripts.check_connections            # read-only checks (no messages sent)
    python -m scripts.check_connections --send     # also send ONE test WhatsApp + ONE test email to yourself

Reads the same .env as the app. Prints a pass/fail line per integration with a hint when it fails.
"""
from __future__ import annotations

import argparse
import smtplib
import sys

import httpx

from app.config import get_settings

OK, FAIL, SKIP = "✅", "❌", "⏭️ "


def line(icon: str, name: str, msg: str) -> None:
    print(f"{icon} {name:<10} {msg}")


def check_llm() -> bool:
    s = get_settings()
    ok_any = False
    from langchain_core.messages import HumanMessage

    if s.groq_api_key:
        try:
            from langchain_groq import ChatGroq

            r = ChatGroq(model=s.groq_model, api_key=s.groq_api_key, timeout=30).invoke([HumanMessage("Reply with: ok")])
            line(OK, "Groq", f"{s.groq_model} answered: {str(r.content).strip()[:40]!r}")
            ok_any = True
        except Exception as exc:
            line(FAIL, "Groq", f"{exc}"[:300] + "\n            hint: check GROQ_API_KEY, and GROQ_MODEL at console.groq.com/docs/models")
    else:
        line(SKIP, "Groq", "GROQ_API_KEY not set")
    if s.google_api_key:
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            r = ChatGoogleGenerativeAI(model=s.gemini_model, google_api_key=s.google_api_key).invoke([HumanMessage("Reply with: ok")])
            line(OK, "Gemini", f"{s.gemini_model} answered: {str(r.content).strip()[:40]!r}")
            ok_any = True
        except Exception as exc:
            line(FAIL, "Gemini", f"{exc}"[:300] + "\n            hint: check GOOGLE_API_KEY, and GEMINI_MODEL at ai.google.dev/gemini-api/docs/models")
    else:
        line(SKIP, "Gemini", "GOOGLE_API_KEY not set")
    if not ok_any:
        line(SKIP, "LLM", "no working LLM -> agents use templates/rules (still fully functional)")
    return ok_any


def check_whatsapp(send: bool) -> bool:
    s = get_settings()
    if s.whatsapp_mode != "live":
        line(SKIP, "WhatsApp", "WHATSAPP_MODE=mock")
        return True
    missing = [k for k in ("whatsapp_token", "whatsapp_phone_number_id") if not getattr(s, k)]
    if missing:
        line(FAIL, "WhatsApp", f"missing {', '.join(m.upper() for m in missing)}")
        return False
    if not s.whatsapp_test_recipient and s.environment != "prod":
        line(FAIL, "WhatsApp", "set WHATSAPP_TEST_RECIPIENT=+<your number> (safety: demo customers are fake numbers)")
        return False
    url = f"https://graph.facebook.com/{s.whatsapp_api_version}/{s.whatsapp_phone_number_id}"
    r = httpx.get(url, params={"fields": "display_phone_number,verified_name,quality_rating"},
                  headers={"Authorization": f"Bearer {s.whatsapp_token}"}, timeout=20)
    if r.status_code >= 400:
        line(FAIL, "WhatsApp", f"{r.status_code} {r.text[:250]}\n            hint: temporary tokens expire after 24h; "
             "create a System User permanent token in Meta Business settings")
        return False
    info = r.json()
    line(OK, "WhatsApp", f"business number {info.get('display_phone_number')} ({info.get('verified_name')}) "
         f"-> test recipient {s.whatsapp_test_recipient or 'REAL CUSTOMERS'}")
    if send:
        from app.mcp_servers.whatsapp_server import send_text

        res = send_text(s.whatsapp_test_recipient or "", "✅ AI Collections Agent: WhatsApp connection test")
        if res.get("ok"):
            extra = " (sent hello_world template: you haven't messaged the business number in 24h — "\
                    "send it any message, then run again)" if res.get("fallback") else ""
            line(OK, "WA send", f"message id {res['message_id']}{extra}")
        else:
            line(FAIL, "WA send", f"{res.get('error')}\n            hint: on a test number, add your phone under "
                 "WhatsApp > API Setup > 'To' (verified recipients)")
            return False
    return True


def check_email(send: bool) -> bool:
    s = get_settings()
    if s.email_mode != "live":
        line(SKIP, "Email", "EMAIL_MODE=mock")
        return True
    if not (s.smtp_user and s.smtp_password):
        line(FAIL, "Email", "missing SMTP_USER / SMTP_PASSWORD")
        return False
    if not s.email_test_recipient and s.environment != "prod":
        line(FAIL, "Email", "set EMAIL_TEST_RECIPIENT=<your email> (safety)")
        return False
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            smtp.login(s.smtp_user, s.smtp_password)
        line(OK, "Email", f"SMTP login ok as {s.smtp_user} -> test recipient {s.email_test_recipient or 'REAL CUSTOMERS'}")
    except smtplib.SMTPAuthenticationError:
        line(FAIL, "Email", "login rejected. Gmail needs 2-Step Verification ON and a 16-letter App Password "
             "(myaccount.google.com/apppasswords), not your normal password")
        return False
    except Exception as exc:
        line(FAIL, "Email", str(exc)[:250])
        return False
    if send:
        from app.mcp_servers.email_server import send_email

        res = send_email(s.email_test_recipient or s.smtp_user, "Connection test",
                         "Hello,\n\nThis is a test email from the AI Collections Agent.\n\nAccounts Team")
        line(OK if res.get("ok") else FAIL, "Email send", res.get("message_id") or res.get("error"))
        return bool(res.get("ok"))
    return True


def check_erp() -> bool:
    s = get_settings()
    if s.erp_backend == "odoo":
        if s.odoo_mode != "live":
            line(SKIP, "Odoo", "ODOO_MODE=mock (uses the local demo data)")
            return True
        if not s.odoo_api_key:
            line(FAIL, "Odoo", "missing ODOO_API_KEY (Odoo > Preferences > Account Security > New API Key)")
            return False
        from app.mcp_servers.odoo_server import OdooError, odoo

        try:
            me = odoo("res.users", "context_get")
            n = odoo("account.move", "search_count", domain=[["move_type", "=", "out_invoice"], ["state", "=", "posted"],
                                                             ["payment_state", "in", ["not_paid", "partial"]]])
            line(OK, "Odoo", f"{s.odoo_url} reachable (lang {me.get('lang')}), {n} unpaid customer invoices")
            return True
        except OdooError as exc:
            hint = "is the Invoicing app installed?" if "account.move" in str(exc) else "check ODOO_URL / ODOO_API_KEY / ODOO_DB"
            line(FAIL, "Odoo", f"{exc}\n            hint: {hint}")
            return False
    if s.zoho_mode != "live":
        line(SKIP, "Zoho", "ZOHO_MODE=mock (uses the local demo data)")
        return True
    from app.mcp_servers.zoho_server import _access_token

    try:
        _access_token()
        line(OK, "Zoho", "OAuth refresh token works")
        return True
    except Exception as exc:
        line(FAIL, "Zoho", str(exc)[:250])
        return False


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # Windows consoles without UTF-8
    ap = argparse.ArgumentParser()
    ap.add_argument("--send", action="store_true", help="send one test WhatsApp and one test email to yourself")
    a = ap.parse_args()
    s = get_settings()
    print(f"\nAI Collections Agent · connection check (ENVIRONMENT={s.environment})\n" + "-" * 60)
    results = [check_llm() or True, check_whatsapp(a.send), check_email(a.send), check_erp()]
    print("-" * 60)
    if all(results):
        print("All configured integrations look good.\n")
        return 0
    print("Fix the ❌ items above, then run this again.\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
