"""Email MCP server (SMTP; works with a Gmail app password on the free tier).

Safety while testing: set EMAIL_TEST_RECIPIENT to your own address; every live email is delivered
there (subject prefixed with the real recipient). Live sending without it is refused unless
ENVIRONMENT=prod.

Run standalone:  python -m app.mcp_servers.email_server --http --port 8103
"""
from __future__ import annotations

import argparse
import html
import json
import smtplib
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage

from mcp.server.mcpserver import MCPServer

from app.config import ROOT_DIR, get_settings

server = MCPServer("email", instructions="Send collection emails to customers over SMTP.")
OUTBOX = ROOT_DIR / "data" / "outbox.jsonl"


def render_html(body: str, rtl: bool) -> str:
    """Branded HTML email (forest green / cream / coral), RTL for Arabic."""
    s = get_settings()
    direction, align = ("rtl", "right") if rtl else ("ltr", "left")
    paragraphs = html.escape(body).replace("\n", "<br>")
    return f"""<!doctype html><html><body style="margin:0;background:#F3EADB;padding:24px 0">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#FFFDF8;border-radius:14px;overflow:hidden;border:1px solid #E2D6C1">
<tr><td style="background:#2D493B;padding:18px 28px;color:#F3EADB;font:700 17px Arial,sans-serif">{html.escape(s.company_name)}
<div style="font:400 12px Arial,sans-serif;color:#FFB59A;margin-top:2px">Accounts Receivable</div></td></tr>
<tr><td dir="{direction}" style="padding:26px 28px;font:15px/1.6 Arial,Tahoma,sans-serif;color:#1F3329;text-align:{align}">{paragraphs}</td></tr>
<tr><td style="padding:14px 28px;background:#F3EADB;border-top:3px solid #FF7F50;font:12px Arial,sans-serif;color:#5E6F65">
This is an automated message from the accounts team. Reply to this email to reach a person.</td></tr>
</table></td></tr></table></body></html>"""


def resolve_recipient(to: str) -> tuple[str | None, str | None]:
    s = get_settings()
    if s.email_test_recipient:
        return s.email_test_recipient, None
    if s.environment != "prod":
        return None, ("Refusing to email a real address outside production. Set EMAIL_TEST_RECIPIENT "
                      "to your own email for testing, or ENVIRONMENT=prod for real customers.")
    return to, None


@server.tool()
def send_email(to: str, subject: str, body: str, rtl: bool = False) -> dict:
    """Send a plain-text + branded HTML email. Set rtl=True for Arabic so it renders right-to-left."""
    s = get_settings()
    msg_id = f"<{uuid.uuid4().hex}@collections-agent>"
    if s.email_mode != "live":
        OUTBOX.parent.mkdir(parents=True, exist_ok=True)
        with OUTBOX.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"id": msg_id, "channel": "email", "to": to, "subject": subject, "body": body,
                                "at": datetime.now(UTC).isoformat()}, ensure_ascii=False) + "\n")
        return {"ok": True, "message_id": msg_id, "mode": "mock"}

    target, err = resolve_recipient(to)
    if err:
        return {"ok": False, "error": err, "mode": "live"}
    em = EmailMessage()
    em["From"] = s.email_from
    em["To"] = target
    em["Subject"] = subject if target == to else f"[TEST → {to}] {subject}"
    em["Message-ID"] = msg_id
    em.set_content(body)
    em.add_alternative(render_html(body, rtl), subtype="html")
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(em)
    except Exception as exc:
        return {"ok": False, "error": str(exc), "mode": "live"}
    return {"ok": True, "message_id": msg_id, "mode": "live", "sent_to": target}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--http", action="store_true")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8103)
    a = p.parse_args()
    if a.http:
        server.run("streamable-http", host=a.host, port=a.port, stateless_http=True, json_response=True)
    else:
        server.run("stdio")
