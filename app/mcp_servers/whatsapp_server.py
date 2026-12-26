"""WhatsApp Cloud API MCP server.

live mode posts to graph.facebook.com using your permanent/test token and phone number id.
Note: Meta only allows free-form text inside the 24h customer-service window; outside it you
must use an approved template (see `send_template`).

Run standalone:  python -m app.mcp_servers.whatsapp_server --http --port 8102
"""
from __future__ import annotations

import argparse
import json
import uuid
from datetime import UTC, datetime

import httpx
from mcp.server.mcpserver import MCPServer

from app.config import ROOT_DIR, get_settings

server = MCPServer("whatsapp", instructions="Send WhatsApp messages to customers via the Meta Cloud API.")
OUTBOX = ROOT_DIR / "data" / "outbox.jsonl"


def _mock_send(kind: str, payload: dict) -> dict:
    OUTBOX.parent.mkdir(parents=True, exist_ok=True)
    msg_id = f"mock-wa-{uuid.uuid4().hex[:12]}"
    with OUTBOX.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"id": msg_id, "channel": "whatsapp", "kind": kind,
                            "at": datetime.now(UTC).isoformat(), **payload}, ensure_ascii=False) + "\n")
    return {"ok": True, "message_id": msg_id, "mode": "mock"}


def _live_post(body: dict) -> dict:
    s = get_settings()
    url = f"https://graph.facebook.com/{s.whatsapp_api_version}/{s.whatsapp_phone_number_id}/messages"
    resp = httpx.post(url, json=body, headers={"Authorization": f"Bearer {s.whatsapp_token}"}, timeout=20)
    if resp.status_code >= 400:
        return {"ok": False, "error": resp.text[:500], "mode": "live"}
    return {"ok": True, "message_id": resp.json()["messages"][0]["id"], "mode": "live"}


@server.tool()
def send_text(to: str, body: str) -> dict:
    """Send a free-form WhatsApp text message. `to` is an E.164 phone number like +97336001234."""
    if get_settings().whatsapp_mode != "live":
        return _mock_send("text", {"to": to, "body": body})
    return _live_post({"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "text",
                       "text": {"preview_url": False, "body": body}})


@server.tool()
def send_template(to: str, template_name: str, language_code: str = "en", parameters: list[str] | None = None) -> dict:
    """Send an approved WhatsApp template (needed outside the 24h window)."""
    params = [{"type": "text", "text": p} for p in (parameters or [])]
    if get_settings().whatsapp_mode != "live":
        return _mock_send("template", {"to": to, "template": template_name, "language": language_code,
                                       "parameters": parameters or []})
    return _live_post({"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "template",
                       "template": {"name": template_name, "language": {"code": language_code},
                                    "components": [{"type": "body", "parameters": params}] if params else []}})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--http", action="store_true")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8102)
    a = p.parse_args()
    if a.http:
        server.run("streamable-http", host=a.host, port=a.port, stateless_http=True, json_response=True)
    else:
        server.run("stdio")
