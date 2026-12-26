"""WhatsApp Cloud API MCP server.

live mode posts to graph.facebook.com using your permanent/test token and phone number id.

Safety while testing: set WHATSAPP_TEST_RECIPIENT to your own WhatsApp number. Every live message
is then delivered to you (with a "[to: <customer>]" header) instead of the customer. Live sending
without it is refused unless ENVIRONMENT=prod.

24-hour rule: Meta only allows free-form text to someone who messaged your number in the last 24h.
Otherwise the API returns error 131047; we then send WHATSAPP_FALLBACK_TEMPLATE (an approved template,
`hello_world` on test numbers) so the customer gets a ping and can reply, which opens the window.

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
OUTSIDE_24H_ERRORS = {131047, 131026}  # re-engagement required / undeliverable


def _mock_send(kind: str, payload: dict) -> dict:
    OUTBOX.parent.mkdir(parents=True, exist_ok=True)
    msg_id = f"mock-wa-{uuid.uuid4().hex[:12]}"
    with OUTBOX.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"id": msg_id, "channel": "whatsapp", "kind": kind,
                            "at": datetime.now(UTC).isoformat(), **payload}, ensure_ascii=False) + "\n")
    return {"ok": True, "message_id": msg_id, "mode": "mock"}


def resolve_recipient(to: str) -> tuple[str | None, str | None]:
    """Return (number to actually send to, error). Applies the test-recipient safety redirect."""
    s = get_settings()
    if s.whatsapp_test_recipient:
        return s.whatsapp_test_recipient, None
    if s.environment != "prod":
        return None, ("Refusing to WhatsApp a real number outside production. Set WHATSAPP_TEST_RECIPIENT "
                      "to your own number for testing, or ENVIRONMENT=prod for real customers.")
    return to, None


def _live_post(body: dict) -> dict:
    s = get_settings()
    url = f"https://graph.facebook.com/{s.whatsapp_api_version}/{s.whatsapp_phone_number_id}/messages"
    try:
        resp = httpx.post(url, json=body, headers={"Authorization": f"Bearer {s.whatsapp_token}"}, timeout=20)
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"network error: {exc}", "mode": "live"}
    if resp.status_code >= 400:
        try:
            err = resp.json().get("error", {})
        except ValueError:
            err = {}
        return {"ok": False, "error": err.get("message") or resp.text[:500],
                "error_code": err.get("code"), "mode": "live"}
    return {"ok": True, "message_id": resp.json()["messages"][0]["id"], "mode": "live"}


def _template_body(to: str, name: str, language: str, params: list[str] | None) -> dict:
    comps = [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}] if params else []
    return {"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "template",
            "template": {"name": name, "language": {"code": language}, "components": comps}}


@server.tool()
def send_text(to: str, body: str) -> dict:
    """Send a free-form WhatsApp text message. `to` is an E.164 phone number like +97336001234."""
    s = get_settings()
    if s.whatsapp_mode != "live":
        return _mock_send("text", {"to": to, "body": body})
    target, err = resolve_recipient(to)
    if err:
        return {"ok": False, "error": err, "mode": "live"}
    text = f"[to: {to}]\n{body}" if target != to else body
    res = _live_post({"messaging_product": "whatsapp", "to": target.lstrip("+"), "type": "text",
                      "text": {"preview_url": False, "body": text[:4096]}})
    if not res["ok"] and res.get("error_code") in OUTSIDE_24H_ERRORS and s.whatsapp_fallback_template:
        fb = _live_post(_template_body(target, s.whatsapp_fallback_template, s.whatsapp_template_language, None))
        if fb["ok"]:
            return {**fb, "fallback": "template", "note": "outside 24h window; sent template so the customer can reply"}
    return {**res, "sent_to": target}


@server.tool()
def send_template(to: str, template_name: str, language_code: str = "en_US", parameters: list[str] | None = None) -> dict:
    """Send an approved WhatsApp template (needed outside the 24h window)."""
    if get_settings().whatsapp_mode != "live":
        return _mock_send("template", {"to": to, "template": template_name, "language": language_code,
                                       "parameters": parameters or []})
    target, err = resolve_recipient(to)
    if err:
        return {"ok": False, "error": err, "mode": "live"}
    return _live_post(_template_body(target, template_name, language_code, parameters))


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
