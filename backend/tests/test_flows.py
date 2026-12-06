"""End-to-end checks of the shop + support business rules (in-memory Mongo, no LLM)."""
import os

os.environ["MONGODB_URI"] = "mongomock://"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import accounts


@pytest.fixture(scope="module")
def c():
    with TestClient(app) as client:
        r = client.post("/api/auth/login", json={"email": "demo@cartly.com", "password": "Demo@123"})
        assert r.status_code == 200, r.text
        client.headers["Authorization"] = "Bearer " + r.json()["token"]
        yield client


def otp_for(c, purpose, payload):
    r = c.post("/api/me/otp/request", json={"purpose": purpose, "payload": payload})
    return r, (r.json().get("sms", []) if r.status_code == 200 else [])


def test_register_search_cart_order_cancel(c):
    r = c.post("/api/auth/register", json={"name": "Asha Rao", "email": "asha@example.com", "phone": "9123456780", "password": "secret1"})
    assert r.status_code == 200
    h = {"Authorization": "Bearer " + r.json()["token"]}
    assert c.post("/api/auth/register", json={"name": "Asha Rao", "email": "asha@example.com", "phone": "9123456781", "password": "secret1"}).status_code == 400

    assert any("Headphones" in p["name"] for p in c.get("/api/products", params={"q": "headphones"}).json())
    a = c.post("/api/me/addresses", headers=h, json={"name": "Asha", "phone": "9123456780", "line1": "12 Park Street", "city": "Hyderabad", "state": "Telangana", "pincode": "500081"}).json()
    cart = c.put("/api/cart", headers=h, json={"product_id": "P016", "qty": 2}).json()
    assert cart["count"] == 2 and cart["delivery_fee"] == 0  # 898 >= 499 -> free delivery
    cart = c.put("/api/cart", headers=h, json={"product_id": "P025", "qty": 0}).json()
    cart = c.put("/api/cart", headers=h, json={"product_id": "P016", "qty": 0}).json()
    cart = c.put("/api/cart", headers=h, json={"product_id": "P013", "qty": 1}).json()
    assert cart["delivery_fee"] == 0  # exactly 499 -> free

    cart = c.put("/api/cart", headers=h, json={"product_id": "P013", "qty": 0}).json()
    cart = c.put("/api/cart", headers=h, json={"product_id": "P021", "qty": 1}).json()
    assert cart["delivery_fee"] == 40  # 399 < 499

    o = c.post("/api/orders", headers=h, json={"address_id": a["id"], "payment_method": "upi"}).json()
    assert o["status"] == "confirmed" and c.get("/api/cart", headers=h).json()["count"] == 0
    r = c.post(f"/api/orders/{o['id']}/cancel", headers=h, json={"reason": "test"}).json()
    assert r["cancelled"] and r["refund"]["status"] == "initiated"
    assert c.post(f"/api/orders/{o['id']}/cancel", headers=h, json={}).status_code == 400


def test_cannot_see_other_users_orders(c):
    r = c.post("/api/auth/register", json={"name": "Other Person", "email": "o@example.com", "phone": "9000000001", "password": "secret1"})
    h = {"Authorization": "Bearer " + r.json()["token"]}
    assert c.get("/api/orders/OD1000000001", headers=h).status_code == 400
    assert c.get("/api/orders", headers=h).json() == []
    assert c.get("/api/orders").status_code == 200  # the demo user still sees theirs


def test_tracking_delay_partner_and_tickets(c):
    from app.ai.tools import ToolBox
    import asyncio

    tb = ToolBox("UDEMO001")
    run = lambda coro: asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.run(coro)

    # delayed order: not out for delivery -> no partner phone leaked
    t = c.get("/api/orders/OD1000000001").json()
    assert t["delayed"] is True
    # out-for-delivery order shows partner via tracking tool
    res = asyncio.run(tb.call("get_order_tracking", {"order_id": "OD1000000002"}))
    assert res["delivery_partner"]["phone"] == "9845012345"
    res = asyncio.run(tb.call("get_order_tracking", {"order_id": "OD1000000001"}))
    assert res["delayed"] and "delivery_partner" not in res and res["days_late"] >= 2

    # ticket rules
    assert "error" in asyncio.run(tb.call("raise_ticket", {"order_id": "OD1000000005", "category": "delivery_delay", "description": "x"}))  # not delayed
    t1 = asyncio.run(tb.call("raise_ticket", {"order_id": "OD1000000001", "category": "delivery_delay", "description": "Late"}))
    assert t1["assigned_to"] == "Bengaluru Central Hub" and t1["already_open"] is False
    t2 = asyncio.run(tb.call("raise_ticket", {"order_id": "OD1000000001", "category": "delivery_delay", "description": "Late again"}))
    assert t2["ticket_id"] == t1["ticket_id"] and t2["already_open"] is True
    assert "error" in asyncio.run(tb.call("escalate_ticket", {"ticket_id": t1["ticket_id"]}))  # still within SLA
    c.post(f"/api/dev/tickets/{t1['ticket_id']}/update", json={"message": "Package located, prioritised.", "status": "in_progress"})
    got = c.get(f"/api/tickets/{t1['ticket_id']}").json()
    assert got["status"] == "in_progress" and len(got["updates"]) == 2

    # overdue refund -> ticket allowed; refund still in window elsewhere -> not allowed
    assert asyncio.run(tb.call("get_refund_status", {"order_id": "OD1000000007"}))["overdue"] is True
    assert "ticket_id" in asyncio.run(tb.call("raise_ticket", {"order_id": "OD1000000007", "category": "refund_delay", "description": "No refund"}))


def test_cancel_and_return_rules(c):
    assert c.post("/api/orders/OD1000000001/cancel", json={}).status_code == 400  # at hub
    assert c.post("/api/orders/OD1000000003/cancel", json={}).status_code == 400  # delivered
    assert c.post("/api/orders/OD1000000004/return", json={"reason": "damaged"}).status_code == 400  # window over
    assert c.post("/api/orders/OD1000000008/return", json={"reason": "damaged"}).status_code == 400  # not returnable
    assert c.post("/api/orders/OD1000000003/return", json={"reason": "nonsense"}).status_code == 400
    ok = c.post("/api/orders/OD1000000003/return", json={"reason": "defective"})
    assert ok.status_code == 200
    assert c.post("/api/orders/OD1000000003/return", json={"reason": "defective"}).status_code == 400  # only once
    # return flow -> refund initiated after QC
    c.post("/api/dev/orders/OD1000000003/advance")
    c.post("/api/dev/orders/OD1000000003/advance")
    d = c.get("/api/orders/OD1000000003").json()
    assert d["status"] == "returned" and d["refund"]["credited_to"].startswith("UPI")


def test_otp_profile_and_order_changes(c):
    # profile: wrong then right code
    r, box = otp_for(c, "profile_update", {"field": "name", "value": "Demo Customer Jr"})
    assert r.status_code == 200 and len(box) == 1
    code = box[0]["text"].split()[0]
    bad = c.post("/api/me/otp/verify", json={"code": "000000" if code != "000000" else "111111"})
    assert bad.status_code == 400 and "attempt" in bad.json()["detail"]
    good = c.post("/api/me/otp/verify", json={"code": code})
    assert good.status_code == 200 and good.json()["user"]["name"] == "Demo Customer Jr"

    # duplicate phone rejected before any OTP is sent
    r, box = otp_for(c, "profile_update", {"field": "phone", "value": "9000000001"})
    assert r.status_code == 400 and not box

    # address change: different city refused, same city ok, second change refused
    new = {"line1": "10 Residency Road", "city": "Mumbai", "state": "MH", "pincode": "400001"}
    r, box = otp_for(c, "order_address", {"order_id": "OD1000000005", "address": new})
    assert r.status_code == 400 and "same city" in r.json()["detail"]
    new["city"] = "Bengaluru"
    r, box = otp_for(c, "order_address", {"order_id": "OD1000000005", "address": new})
    assert r.status_code == 200
    assert c.post("/api/me/otp/verify", json={"code": box[0]["text"].split()[0]}).status_code == 200
    r, _ = otp_for(c, "order_address", {"order_id": "OD1000000005", "address": new})
    assert r.status_code == 400 and "only once" in r.json()["detail"]
    # shipped order address change refused
    r, _ = otp_for(c, "order_address", {"order_id": "OD1000000001", "address": new})
    assert r.status_code == 400

    # phone change: allowed twice, third refused
    for n in ("9811111111", "9822222222"):
        r, box = otp_for(c, "order_phone", {"order_id": "OD1000000002", "phone": n})
        assert r.status_code == 200
        assert c.post("/api/me/otp/verify", json={"code": box[0]["text"].split()[0]}).status_code == 200
    r, _ = otp_for(c, "order_phone", {"order_id": "OD1000000002", "phone": "9833333333"})
    assert r.status_code == 400


def test_policy_search_finds_right_doc(c):
    from app.ai.rag import get_kb

    kb = get_kb()
    cases = {
        "how many days to get refund on credit card": "Refund Policy",
        "can I cancel after it is shipped": "Order Cancellation Policy",
        "return window for shoes": "Returns Policy",
        "delivery partner phone number": "Delivery, Tracking and Delays",
        "how many times can I change delivery address": "Changing Address or Phone Number on an Order",
        "escalate my ticket": "Tickets, Complaints and Escalation",
    }
    for q, title in cases.items():
        top = kb.search(q, k=2)
        assert top and title in [t["source"] for t in top], (q, top)
