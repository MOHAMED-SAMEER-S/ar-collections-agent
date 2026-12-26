"""Live-mode safety: test-recipient redirect, refusal outside prod, 24h template fallback, reply mapping."""
from __future__ import annotations

import httpx
import pytest

from app.config import get_settings


@pytest.fixture
def live_settings(monkeypatch):
    s = get_settings()
    for k, v in {"whatsapp_mode": "live", "email_mode": "live", "whatsapp_token": "t", "whatsapp_phone_number_id": "123",
                 "whatsapp_test_recipient": "+97333000001", "email_test_recipient": "me@example.com",
                 "smtp_user": "u", "smtp_password": "p", "environment": "test"}.items():
        monkeypatch.setattr(s, k, v)
    return s


class FakeResp:
    def __init__(self, status, payload):
        self.status_code, self._p, self.text = status, payload, str(payload)

    def json(self):
        return self._p


def test_whatsapp_redirects_to_test_recipient(live_settings, monkeypatch):
    from app.mcp_servers import whatsapp_server as wa

    sent = []
    monkeypatch.setattr(httpx, "post", lambda url, json, headers, timeout: sent.append(json) or
                        FakeResp(200, {"messages": [{"id": "wamid.1"}]}))
    res = wa.send_text("+97336000003", "hello")
    assert res["ok"] and res["sent_to"] == "+97333000001"
    assert sent[0]["to"] == "97333000001"
    assert sent[0]["text"]["body"].startswith("[to: +97336000003]")


def test_whatsapp_refuses_real_numbers_outside_prod(live_settings, monkeypatch):
    from app.mcp_servers import whatsapp_server as wa

    monkeypatch.setattr(live_settings, "whatsapp_test_recipient", None)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("must not call Meta"))
    res = wa.send_text("+97336000003", "hello")
    assert not res["ok"] and "WHATSAPP_TEST_RECIPIENT" in res["error"]


def test_whatsapp_falls_back_to_template_outside_24h(live_settings, monkeypatch):
    from app.mcp_servers import whatsapp_server as wa

    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append(json)
        if json["type"] == "text":
            return FakeResp(400, {"error": {"code": 131047, "message": "Re-engagement message"}})
        return FakeResp(200, {"messages": [{"id": "wamid.tpl"}]})

    monkeypatch.setattr(httpx, "post", fake_post)
    res = wa.send_text("+97336000003", "hello")
    assert res["ok"] and res["fallback"] == "template"
    assert calls[1]["template"]["name"] == "hello_world"


def test_email_redirect_and_refusal(live_settings, monkeypatch):
    import smtplib

    from app.mcp_servers import email_server as em

    delivered = []

    class FakeSMTP:
        def __init__(self, *a, **k): ...
        def __enter__(self): return self
        def __exit__(self, *a): ...
        def starttls(self): ...
        def login(self, u, p): ...
        def send_message(self, m): delivered.append(m)

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    res = em.send_email("accounts05@example.com", "Reminder", "مرحبا", rtl=True)
    assert res["ok"] and delivered[0]["To"] == "me@example.com"
    assert delivered[0]["Subject"].startswith("[TEST → accounts05@example.com]")
    assert 'dir="rtl"' in delivered[0].get_body(("html",)).get_content()

    monkeypatch.setattr(live_settings, "email_test_recipient", None)
    assert "EMAIL_TEST_RECIPIENT" in em.send_email("x@example.com", "s", "b")["error"]


def test_reply_from_test_phone_maps_to_last_messaged_customer(fresh_db, monkeypatch):
    from app.services import runs

    monkeypatch.setattr(get_settings(), "whatsapp_test_recipient", "+97333000001")
    runs.run_case(18)  # last outbound WhatsApp... customer 18 prefers email, so also message a WhatsApp one
    runs.run_case(7)   # Amwaj Interiors, WhatsApp
    assert runs.find_customer_by_phone("97333000001") == 7
    assert runs.find_customer_by_phone("+97336000009") == 9  # real customer numbers still map normally
