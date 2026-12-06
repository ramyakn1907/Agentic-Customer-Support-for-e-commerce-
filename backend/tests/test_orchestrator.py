"""Orchestrator plumbing with a scripted fake Groq client (no network, no API key)."""
import os

os.environ["MONGODB_URI"] = "mongomock://"
os.environ["GROQ_API_KEY"] = "test"

import json
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from app.ai import orchestrator
from app.config import get_settings
from app.main import app


def tool_call(name, args, cid="c1"):
    return NS(id=cid, function=NS(name=name, arguments=json.dumps(args)))


class FakeGroq:
    """First call = router JSON, then scripted agent turns."""

    def __init__(self, script):
        self.script, self.calls = list(script), []
        self.chat = NS(completions=NS(create=self.create))

    async def create(self, **kw):
        self.calls.append(kw)
        out = self.script.pop(0)
        if isinstance(out, dict):  # router
            return NS(choices=[NS(message=NS(content=json.dumps(out), tool_calls=None))])
        content, calls = out
        return NS(choices=[NS(message=NS(content=content, tool_calls=calls))])


@pytest.fixture
def client():
    get_settings().groq_api_key = "test"  # settings are cached across test modules
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"email": "demo@cartly.com", "password": "Demo@123"})
        c.headers["Authorization"] = "Bearer " + r.json()["token"]
        c.delete("/api/chat/history")
        yield c


def test_delay_flow_uses_minimal_tools_and_scopes_tools_to_agents(client, monkeypatch):
    fake = FakeGroq([
        {"agents": ["orders", "tickets"], "reason": "delay + complaint"},
        (None, [tool_call("find_order", {"keyword": "smartwatch"})]),
        (None, [tool_call("get_order_tracking", {"order_id": "OD1000000001"}, "c2")]),
        ("Sorry about the delay! It was due 3 days ago. Shall I raise a complaint with the hub?", None),
    ])
    monkeypatch.setattr(orchestrator, "_client", lambda: fake)
    r = client.post("/api/chat", json={"message": "my smartwatch hasn't arrived"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "delay" in body["reply"].lower()
    assert body["agents"] == ["Orders & Tracking", "Complaints & Tickets"]
    assert [t["tool"] for t in body["trace"]] == ["find_order", "get_order_tracking"]
    assert all(t["result_chars"] < 600 for t in body["trace"])  # only small payloads reached the model

    agent_call = fake.calls[1]
    exposed = {t["function"]["name"] for t in agent_call["tools"]}
    assert "raise_ticket" in exposed and "cancel_order" in exposed
    assert "request_profile_update" not in exposed  # profile agent not selected -> tool not exposed
    assert "Maya" in agent_call["messages"][0]["content"] and "Demo" in agent_call["messages"][0]["content"]
    # tool results were passed back to the model as tool messages
    assert any(m["role"] == "tool" for m in fake.calls[3]["messages"])

    # session remembers agents and focus order; history is persisted
    h = client.get("/api/chat/history").json()["messages"]
    assert [m["role"] for m in h] == ["user", "assistant"]
    fake2 = FakeGroq([{"agents": ["tickets", "orders"]}, ("Done.", None)])
    monkeypatch.setattr(orchestrator, "_client", lambda: fake2)
    client.post("/api/chat", json={"message": "yes please"})
    sys_prompt = fake2.calls[1]["messages"][0]["content"]
    assert "OD1000000001" in sys_prompt  # follow-up knows which order we were discussing


def test_cancel_needs_confirmation_and_otp_sms_is_returned(client, monkeypatch):
    fake = FakeGroq([
        {"agents": ["orders"]},
        (None, [tool_call("cancel_order", {"order_id": "OD1000000005", "confirmed": False})]),
        ("Just to confirm, you'd like to cancel order OD1000000005?", None),
    ])
    monkeypatch.setattr(orchestrator, "_client", lambda: fake)
    r = client.post("/api/chat", json={"message": "cancel OD1000000005"}).json()
    assert "confirm" in r["reply"]
    assert client.get("/api/orders/OD1000000005").json()["status"] == "confirmed"  # not cancelled without confirmation

    fake = FakeGroq([
        {"agents": ["profile"]},
        (None, [tool_call("request_profile_update", {"field": "name", "new_value": "Demo Q"})]),
        ("I've sent an OTP to the number ending 3210. Please share it.", None),
    ])
    monkeypatch.setattr(orchestrator, "_client", lambda: fake)
    r = client.post("/api/chat", json={"message": "change my name to Demo Q"}).json()
    assert len(r["sms"]) == 1 and "verification code" in r["sms"][0]["text"]
    code = r["sms"][0]["text"].split()[0]
    fake = FakeGroq([{"agents": ["profile"]}, (None, [tool_call("verify_otp", {"code": code})]), ("All set, your name is updated!", None)])
    monkeypatch.setattr(orchestrator, "_client", lambda: fake)
    client.post("/api/chat", json={"message": code})
    assert client.get("/api/me").json()["name"] == "Demo Q"


def test_router_failure_falls_back_to_keywords():
    assert orchestrator._fallback_route("where is my order", []) == ["orders"]
    assert orchestrator._fallback_route("raise a complaint ticket for my delayed order", [])[:2] == ["tickets", "orders"]
    assert orchestrator._fallback_route("123456", ["profile"]) == ["profile"]
    assert orchestrator._fallback_route("hello", []) == ["chitchat"]
