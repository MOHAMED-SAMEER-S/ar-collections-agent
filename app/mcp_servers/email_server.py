"""Email MCP server (SMTP; works with a Gmail app password on the free tier).

Run standalone:  python -m app.mcp_servers.email_server --http --port 8103
"""
from __future__ import annotations

import argparse
import json
import smtplib
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage

from mcp.server.mcpserver import MCPServer

from app.config import ROOT_DIR, get_settings

server = MCPServer("email", instructions="Send collection emails to customers over SMTP.")
OUTBOX = ROOT_DIR / "data" / "outbox.jsonl"


@server.tool()
def send_email(to: str, subject: str, body: str, rtl: bool = False) -> dict:
    """Send a plain-text + HTML email. Set rtl=True for Arabic so it renders right-to-left."""
    s = get_settings()
    msg_id = f"<{uuid.uuid4().hex}@collections-agent>"
    if s.email_mode != "live":
        OUTBOX.parent.mkdir(parents=True, exist_ok=True)
        with OUTBOX.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"id": msg_id, "channel": "email", "to": to, "subject": subject, "body": body,
                                "at": datetime.now(UTC).isoformat()}, ensure_ascii=False) + "\n")
        return {"ok": True, "message_id": msg_id, "mode": "mock"}

    em = EmailMessage()
    em["From"], em["To"], em["Subject"], em["Message-ID"] = s.email_from, to, subject, msg_id
    em.set_content(body)
    direction = "rtl" if rtl else "ltr"
    html_body = body.replace("\n", "<br>")
    em.add_alternative(f'<div dir="{direction}" style="font-family:Arial,sans-serif">{html_body}</div>', subtype="html")
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(em)
    except Exception as exc:
        return {"ok": False, "error": str(exc), "mode": "live"}
    return {"ok": True, "message_id": msg_id, "mode": "live"}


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
