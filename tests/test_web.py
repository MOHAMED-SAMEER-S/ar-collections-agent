"""Web dashboard: static app is served and its JSON endpoints return what the UI renders."""
from fastapi.testclient import TestClient

from app.api.main import app

H = {"X-API-Key": "test-key"}


def test_web_app_and_ui_endpoints(fresh_db):
    with TestClient(app) as c:
        assert c.get("/", follow_redirects=False).headers["location"] == "/app/"
        page = c.get("/app/")
        assert page.status_code == 200 and "Collections Agent" in page.text
        assert c.get("/app/app.js").status_code == 200 and c.get("/app/app.css").status_code == 200

        cfg = c.get("/api/ui/config").json()
        assert cfg["currency"] == "BHD" and {i["name"] for i in cfg["integrations"]} >= {"WhatsApp", "Email", "LLM"}
        assert cfg["dev_api_key"] is None  # only exposed when ENVIRONMENT=dev

        c.post("/runs/collection", json={"limit": 5}, headers=H)
        c.post("/simulate/inbound", json={"customer_id": 7, "text": "will pay next week"}, headers=H)

        ov = c.get("/api/ui/overview").json()
        assert [b["bucket"] for b in ov["ageing"]] == ["1–30", "31–60", "61–90", "90+"]
        assert sum(ov["tiers"].values()) >= 15 and ov["funnel"][0]["label"] == "In queue"
        assert ov["activity"] and ov["activity"][0]["at"].endswith("+00:00")

        people = c.get("/api/ui/customers").json()
        assert len(people) == 20 and people[0]["last"] is not None  # most recent conversation first

        d = c.get("/api/ui/customers/7").json()
        assert d["customer"]["name"] and d["messages"][-1]["direction"] == "out"

        inv = d["open_invoices"][0]["number"]
        assert c.post("/api/ui/customers/7/payments", json={"invoice_number": inv}).status_code == 401
        paid = c.post("/api/ui/customers/7/payments", json={"invoice_number": inv}, headers=H).json()
        assert paid["status"] == "paid"
        assert c.post("/api/ui/customers/7/payments", json={"invoice_number": "NOPE"}, headers=H).status_code == 404

        appr = c.get("/approvals").json()
        assert appr and "risk" in appr[0]
