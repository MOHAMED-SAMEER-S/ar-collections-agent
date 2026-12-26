from fastapi.testclient import TestClient

from app.api.main import app

H = {"X-API-Key": "test-key"}


def test_api_flow(fresh_db):
    with TestClient(app) as c:
        assert c.get("/health").json()["status"] == "ok"
        q = c.get("/queue").json()
        assert q and q[0]["score"] >= q[-1]["score"]

        assert c.post("/runs/collection", json={"limit": 3}).status_code == 401
        run = c.post("/runs/collection", json={"limit": 3}, headers=H).json()
        assert run["customers"] == 3

        pending = c.get("/approvals").json()
        assert pending, "top-3 riskiest customers should need approval"
        d = c.post(f"/approvals/{pending[0]['id']}/decision", json={"action": "approve", "user": "api"}, headers=H)
        assert d.json()["outcome"] == "sent"
        again = c.post(f"/approvals/{pending[0]['id']}/decision", json={"action": "approve"}, headers=H)
        assert again.status_code == 400

        r = c.post("/simulate/inbound", json={"customer_id": 9, "text": "already paid yesterday"}, headers=H).json()
        assert r["intent"]["intent"] == "already_paid"
        conv = c.get("/customers/9/conversation").json()
        assert [m["direction"] for m in conv["messages"]][-2:] == ["in", "out"]
        assert c.get("/kpis").json()["messages_sent"] >= 2
        assert c.get("/audit?limit=5").status_code == 200


def test_whatsapp_webhook(fresh_db):
    with TestClient(app) as c:
        ok = c.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me",
                                                "hub.challenge": "42"})
        assert ok.text == "42"
        bad = c.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "x",
                                                 "hub.challenge": "42"})
        assert bad.status_code == 403
        payload = {"entry": [{"changes": [{"value": {"messages": [
            {"from": "97336000007", "type": "text", "text": {"body": "We will pay on Sunday"}}]}}]}]}
        assert c.post("/webhooks/whatsapp", json=payload).json() == {"received": 1}
        conv = c.get("/customers/7/conversation").json()["messages"]
        assert conv[-2]["intent"] == "will_pay"
