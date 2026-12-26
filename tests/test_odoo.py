"""Odoo MCP server: JSON-2 request shape, live sync mapping, chatter + payment write-back (Odoo mocked)."""
from __future__ import annotations

from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db.models import Customer, Invoice, InvoiceStatus


class FakeOdoo:
    """Tiny in-memory Odoo that answers the JSON-2 calls the server makes."""

    def __init__(self):
        due = (date.today() - timedelta(days=40)).isoformat()
        self.calls = []
        self.moves = [{"id": 501, "name": "INV/2026/00501", "partner_id": [77, "Sitra Steel"], "invoice_date": "2026-10-01",
                       "invoice_date_due": due, "amount_untaxed": 1000.0, "amount_tax": 100.0, "amount_total": 1100.0,
                       "amount_residual": 1100.0, "payment_state": "not_paid", "state": "posted"}]
        self.partners = {77: {"id": 77, "name": "Sitra Steel", "email": "ap@sitra.example", "phone": "+97317000077",
                              "lang": "ar_001", "credit_limit": 5000.0, "child_ids": [78]}, 78: {"id": 78, "name": "Huda Ali"}}

    def __call__(self, model, method, **p):
        self.calls.append((model, method, p))
        if (model, method) == ("account.move", "search_read"):
            return [m for m in self.moves if m["payment_state"] in ("not_paid", "partial")]
        if (model, method) == ("res.partner", "read"):
            return [self.partners[i] for i in p["ids"]]
        if (model, method) == ("account.move", "message_post"):
            return [900]
        if (model, method) == ("account.payment.register", "create"):
            return [42]
        if (model, method) == ("account.payment.register", "action_create_payments"):
            self.moves[0]["payment_state"] = "paid"
            return True
        raise AssertionError(f"unexpected call {model}.{method}")


@pytest.fixture
def odoo_live(fresh_db, monkeypatch):
    from app.mcp_servers import odoo_server

    fake = FakeOdoo()
    monkeypatch.setattr(odoo_server, "odoo", fake)
    monkeypatch.setattr(get_settings(), "odoo_mode", "live")
    return fake


def test_json2_request_shape(monkeypatch):
    from app.mcp_servers import odoo_server

    s = get_settings()
    monkeypatch.setattr(s, "odoo_url", "http://odoo.test:8069/")
    monkeypatch.setattr(s, "odoo_api_key", "secret-key")
    monkeypatch.setattr(s, "odoo_db", "prod")
    seen = {}

    class R:
        status_code = 200
        def json(self):
            return [{"id": 1}]

    def fake_post(url, json, headers, timeout):
        seen.update(url=url, json=json, headers=headers)
        return R()

    monkeypatch.setattr(httpx, "post", fake_post)
    odoo_server.odoo("res.partner", "search_read", domain=[["is_company", "=", True]], fields=["name"])
    assert seen["url"] == "http://odoo.test:8069/json/2/res.partner/search_read"
    assert seen["headers"]["Authorization"] == "bearer secret-key"
    assert seen["headers"]["X-Odoo-Database"] == "prod"
    assert seen["json"] == {"domain": [["is_company", "=", True]], "fields": ["name"]}


def test_odoo_error_is_readable(monkeypatch):
    from app.mcp_servers import odoo_server

    class R:
        status_code = 401
        text = "unauthorized"
        def json(self):
            return {"name": "werkzeug.exceptions.Unauthorized", "message": "Invalid apikey"}

    monkeypatch.setattr(httpx, "post", lambda *a, **k: R())
    with pytest.raises(odoo_server.OdooError, match="401: Invalid apikey"):
        odoo_server.odoo("res.users", "context_get")


def test_live_sync_mirrors_odoo(odoo_live):
    from app.mcp_servers.odoo_server import sync_overdue_invoices

    res = sync_overdue_invoices()
    assert res["created"] == 1
    domain = odoo_live.calls[0][2]["domain"]
    assert ["move_type", "=", "out_invoice"] in domain and ["state", "=", "posted"] in domain
    from app.db.session import session_scope

    with session_scope() as s:
        c = s.scalar(select(Customer).where(Customer.odoo_partner_id == 77))
        assert (c.language, c.contact_person, c.preferred_channel) == ("ar", "Huda Ali", "whatsapp")
        inv = s.scalar(select(Invoice).where(Invoice.odoo_move_id == 501))
        assert str(inv.total) == "1100.000" and inv.status == InvoiceStatus.overdue


def test_notes_disputes_and_payments_write_back(odoo_live):
    from app.mcp_servers import odoo_server as srv

    srv.sync_overdue_invoices()
    assert srv.add_invoice_comment("INV/2026/00501", "Reminder sent")["ok"]
    assert srv.mark_invoice_disputed("INV/2026/00501", "goods not received")["ok"]
    posts = [p for m, meth, p in odoo_live.calls if meth == "message_post"]
    assert posts[0]["ids"] == [501] and posts[0]["subtype_xmlid"] == "mail.mt_note"
    assert "goods not received" in posts[1]["body"]

    from app.db.session import session_scope

    with session_scope() as s:  # undo the dispute so we can pay
        s.scalar(select(Invoice).where(Invoice.odoo_move_id == 501)).status = InvoiceStatus.overdue
    res = srv.record_payment("INV/2026/00501", "1100.000")
    assert res["status"] == "paid"
    create = next(p for m, meth, p in odoo_live.calls if m == "account.payment.register" and meth == "create")
    assert create["context"] == {"active_model": "account.move", "active_ids": [501]}
    assert srv.sync_overdue_invoices()["unpaid_in_odoo"] == 0
