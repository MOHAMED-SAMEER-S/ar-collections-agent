import asyncio

from app.mcp_servers.client import alist_tools, call_tool


def test_mcp_servers_expose_tools():
    for erp in ("erp", "odoo", "zoho"):
        assert "list_overdue_invoices" in asyncio.run(alist_tools(erp))
    assert {"send_text", "send_template"} <= set(asyncio.run(alist_tools("whatsapp")))
    assert asyncio.run(alist_tools("email")) == ["send_email"]


def test_erp_tools_roundtrip(seeded_db):
    overdue = call_tool("erp", "list_overdue_invoices")["invoices"]
    assert overdue and all(i["days_overdue"] > 0 for i in overdue)
    acc = call_tool("erp", "get_customer_account", {"customer_id": overdue[0]["customer_id"]})
    assert acc["customer"]["name"]
    inv = overdue[0]["number"]
    assert call_tool("erp", "add_invoice_comment", {"invoice_number": inv, "comment": "test"})["ok"]
    paid = call_tool("erp", "record_payment", {"invoice_number": inv, "amount": overdue[0]["balance"]})
    assert paid["status"] == "paid" and paid["balance"] == "0.000"
    assert "error" in call_tool("erp", "get_customer_account", {"customer_id": 9999})


def test_mock_channels():
    assert call_tool("whatsapp", "send_text", {"to": "+97336000001", "body": "hi"})["mode"] == "mock"
    assert call_tool("email", "send_email", {"to": "a@example.com", "subject": "s", "body": "b"})["ok"]
