import random
import re
from datetime import timedelta

from ..db import get_db
from . import catalog, policies as P
from .common import ServiceError, as_utc, fmt_date, fmt_dt, new_id, now

PARTNER_NAMES = ["Ravi Kumar", "Imran Sheikh", "Suresh Babu", "Anita Verma", "Deepak Singh", "Mohan Raj"]


# ---------- helpers ----------

def clean_address(a: dict) -> dict:
    line1, city, state, pin = (a.get("line1") or "").strip(), (a.get("city") or "").strip(), (a.get("state") or "").strip(), (a.get("pincode") or "").strip()
    if len(line1) < 5 or not city or not state:
        raise ServiceError("Please provide the full address: street/house details, city and state.", "invalid_address")
    if not re.match(r"^\d{6}$", pin):
        raise ServiceError("Pincode must be 6 digits.", "invalid_pincode")
    return {"line1": line1, "city": city, "state": state, "pincode": pin}


def is_delayed(o: dict) -> bool:
    return o["status"] in P.IN_TRANSIT_STATUSES and now() > as_utc(o["expected_delivery"])


async def _get_order(user_id: str, order_id: str) -> dict:
    o = await get_db().orders.find_one({"_id": order_id.strip().upper(), "user_id": user_id})
    if not o:
        raise ServiceError(f"I couldn't find order {order_id} on your account.", "not_found")
    return o


def _push_status(o_status: str, note: str) -> dict:
    return {"status": o_status, "label": P.STATUS_LABELS[o_status], "at": now(), "note": note}


async def _pick_hub(city: str) -> dict:
    db = get_db()
    hub = await db.hubs.find_one({"city": {"$regex": f"^{re.escape(city)}$", "$options": "i"}})
    return hub or (await db.hubs.find_one({}))


# ---------- views ----------

def summary(o: dict) -> dict:
    return {
        "id": o["_id"],
        "status": o["status"],
        "status_label": P.STATUS_LABELS[o["status"]],
        "placed_on": fmt_date(o["created_at"]),
        "total": o["total"],
        "payment_method": P.PAYMENT_LABELS[o["payment_method"]],
        "payment_status": o["payment_status"],
        "item_count": sum(i["qty"] for i in o["items"]),
        "items": [{"name": i["name"], "qty": i["qty"], "image": i["image"]} for i in o["items"]],
        "expected_delivery": fmt_date(o["expected_delivery"]) if o["status"] in P.IN_TRANSIT_STATUSES else None,
        "delivered_on": fmt_date(o.get("delivered_at")),
        "delayed": is_delayed(o),
        "on_hold": bool(o.get("on_hold")),
        "rescheduled": bool(o.get("rescheduled")),
    }


def eligibility(o: dict) -> dict:
    """What the customer can still do with this order right now, and why not."""
    out: dict = {}
    out["cancel"] = o["status"] in P.CANCELLABLE_STATUSES
    out["address_change"] = o["status"] in P.ADDRESS_CHANGE_STATUSES and o.get("address_changes", 0) < P.MAX_ADDRESS_CHANGES
    out["phone_change"] = o["status"] in P.PHONE_CHANGE_STATUSES and o.get("phone_changes", 0) < P.MAX_PHONE_CHANGES
    rt = _return_check(o)
    out["return"] = rt is None
    out["return_blocked_reason"] = rt
    return out


async def detail(user_id: str, order_id: str) -> dict:
    o = await _get_order(user_id, order_id)
    s = summary(o)
    s.update(
        {
            "subtotal": o["subtotal"],
            "delivery_fee": o["delivery_fee"],
            "address": o["address"],
            "contact_phone": o["contact_phone"],
            "items": [{**i} for i in o["items"]],
            "eligibility": eligibility(o),
            "return": _return_view(o),
            "refund": _refund_view(o),
            "timeline": [{"status": h["status"], "label": h["label"], "at": fmt_dt(h["at"]), "note": h.get("note")} for h in o["status_history"]],
        }
    )
    return s


async def list_orders(user_id: str, status: str | None = None, limit: int = 20) -> list[dict]:
    q: dict = {"user_id": user_id}
    if status:
        q["status"] = status
    rows = await get_db().orders.find(q).sort("created_at", -1).to_list(limit)
    return [summary(o) for o in rows]


async def tracking(user_id: str, order_id: str) -> dict:
    o = await _get_order(user_id, order_id)
    delayed = is_delayed(o)
    res = {
        "order_id": o["_id"],
        "status": P.STATUS_LABELS[o["status"]],
        "expected_delivery": fmt_date(o["expected_delivery"]) if o["status"] in P.IN_TRANSIT_STATUSES else None,
        "delivered_on": fmt_date(o.get("delivered_at")),
        "delayed": delayed,
        "on_hold": bool(o.get("on_hold")),
        "rescheduled": bool(o.get("rescheduled")),
        "days_late": max((now() - as_utc(o["expected_delivery"])).days, 0) if delayed else 0,
        "last_updates": [{"status": h["label"], "at": fmt_dt(h["at"]), "note": h.get("note")} for h in o["status_history"][-3:]],
    }
    if o["status"] in {"shipped", "at_hub", "out_for_delivery"}:
        res["current_hub"] = o["hub"]["name"]
    if o["status"] == "out_for_delivery" and o.get("delivery_partner"):
        res["delivery_partner"] = o["delivery_partner"]
    return res


# ---------- place ----------

async def place_order(user_id: str, address_id: str, payment_method: str) -> dict:
    db = get_db()
    if payment_method not in P.PAYMENT_LABELS:
        raise ServiceError("Please choose a valid payment method.", "bad_payment")
    user = await db.users.find_one({"_id": user_id})
    addr = next((a for a in user.get("addresses", []) if a["id"] == address_id), None)
    if not addr:
        raise ServiceError("Please select a delivery address.", "no_address")
    cart = await catalog.cart_view(user_id)
    if not cart["items"] or cart["count"] == 0:
        raise ServiceError("Your cart is empty.", "empty_cart")

    items = []
    for line in cart["items"]:
        res = await db.products.update_one({"_id": line["id"], "stock": {"$gte": line["qty"]}}, {"$inc": {"stock": -line["qty"]}})
        if res.modified_count == 0:
            raise ServiceError(f"Sorry, {line['name']} no longer has enough stock.", "out_of_stock")
        p = await db.products.find_one({"_id": line["id"]})
        items.append(
            {
                "product_id": line["id"],
                "name": line["name"],
                "price": line["price"],
                "qty": line["qty"],
                "image": line["image"],
                "returnable": p.get("returnable", True),
                "return_window_days": p.get("return_window_days", 7),
            }
        )
    hub = await _pick_hub(addr["city"])
    t = now()
    o = {
        "_id": new_id("OD", 10),
        "user_id": user_id,
        "items": items,
        "subtotal": cart["subtotal"],
        "delivery_fee": cart["delivery_fee"],
        "total": cart["total"],
        "payment_method": payment_method,
        "payment_status": "pending" if payment_method == "cod" else "paid",
        "status": "confirmed",
        "status_history": [_push_status("confirmed", "Your order has been placed.")],
        "address": {k: addr[k] for k in ("line1", "city", "state", "pincode")},
        "contact_phone": addr["phone"],
        "address_changes": 0,
        "phone_changes": 0,
        "hub": {"id": hub["_id"], "name": hub["name"], "city": hub["city"], "phone": hub["phone"]},
        "delivery_partner": None,
        "created_at": t,
        "expected_delivery": t + timedelta(days=5),
        "delivered_at": None,
        "return": None,
        "refund": None,
    }
    await db.orders.insert_one(o)
    await db.users.update_one({"_id": user_id}, {"$set": {"cart": []}})
    return summary(o)


# ---------- cancel ----------

async def cancel(user_id: str, order_id: str, reason: str = "") -> dict:
    o = await _get_order(user_id, order_id)
    if o["status"] == "cancelled":
        raise ServiceError("This order is already cancelled.", "already_cancelled")
    if o["status"] not in P.CANCELLABLE_STATUSES:
        if o["status"] in {"delivered", "return_requested", "return_picked", "returned"}:
            raise ServiceError("This order has already been delivered, so it can't be cancelled. If there's an issue with the product you can request a return instead.", "not_cancellable")
        raise ServiceError(f"This order is already {P.STATUS_LABELS[o['status']].lower()}, so it can no longer be cancelled. Once it reaches you, you can refuse delivery or request a return.", "not_cancellable")
    db = get_db()
    upd = {"status": "cancelled"}
    note = f"Cancelled by customer. Reason: {reason or 'not specified'}"
    for i in o["items"]:
        await db.products.update_one({"_id": i["product_id"]}, {"$inc": {"stock": i["qty"]}})
    refund = None
    if o["payment_status"] == "paid":
        refund = _new_refund(o, o["total"], "Order cancelled")
        upd["refund"] = refund
        upd["payment_status"] = "refund_initiated"
    await db.orders.update_one({"_id": o["_id"]}, {"$set": upd, "$push": {"status_history": _push_status("cancelled", note)}})
    return {"order_id": o["_id"], "cancelled": True, "refund": _public_refund(refund) if refund else None, "note": None if refund else "No payment was collected (Cash on Delivery), so there is nothing to refund."}


# ---------- return / refund ----------

def _new_refund(o: dict, amount: int, why: str) -> dict:
    m = o["payment_method"]
    to_wallet = m == "cod"
    days = P.REFUND_DAYS[m]
    t = now()
    return {
        "id": new_id("RF", 8),
        "amount": amount,
        "method": "wallet" if to_wallet else m,
        "reason": why,
        "status": "initiated" if days else "completed",
        "initiated_at": t,
        "expected_by": t + timedelta(days=days),
    }


def _public_refund(r: dict) -> dict:
    return {
        "refund_id": r["id"],
        "amount": r["amount"],
        "credited_to": P.PAYMENT_LABELS[r["method"]] + (" (original payment method)" if r["method"] != "wallet" else ""),
        "status": r["status"],
        "initiated_on": fmt_date(r["initiated_at"]),
        "expected_by": fmt_date(r["expected_by"]),
    }


def _refund_view(o: dict) -> dict | None:
    r = o.get("refund")
    if not r:
        return None
    # Status only becomes "completed" when the payment side confirms it (see complete_refund);
    # passing the expected date alone must never be reported to the customer as "credited".
    return _public_refund(r)


def _return_view(o: dict) -> dict | None:
    r = o.get("return")
    if not r:
        return None
    return {"return_id": r["id"], "status": P.STATUS_LABELS[r["status"]], "reason": P.RETURN_REASONS[r["reason"]], "requested_on": fmt_date(r["requested_at"]), "pickup_by": fmt_date(r.get("pickup_by"))}


def _return_check(o: dict) -> str | None:
    """None if a return can be requested, otherwise the reason it can't."""
    if o["status"] in {"return_requested", "return_picked", "returned"}:
        return "A return has already been requested for this order."
    if o["status"] == "cancelled":
        return "This order was cancelled."
    if o["status"] != "delivered":
        return "Returns can only be requested after the order is delivered."
    if not all(i.get("returnable", True) for i in o["items"]):
        return "This item is not eligible for return as per its category policy."
    window = min(i.get("return_window_days", 7) for i in o["items"])
    deadline = as_utc(o["delivered_at"]) + timedelta(days=window)
    if now() > deadline:
        return f"The {window}-day return window ended on {fmt_date(deadline)}."
    return None


async def request_return(user_id: str, order_id: str, reason_code: str, comment: str = "") -> dict:
    o = await _get_order(user_id, order_id)
    if reason_code not in P.RETURN_REASONS:
        raise ServiceError("Please pick a valid return reason: " + ", ".join(P.RETURN_REASONS), "bad_reason")
    blocked = _return_check(o)
    if blocked:
        raise ServiceError(blocked, "not_returnable")
    t = now()
    ret = {"id": new_id("RT", 8), "reason": reason_code, "comment": comment, "status": "return_requested", "requested_at": t, "pickup_by": t + timedelta(days=2)}
    await get_db().orders.update_one(
        {"_id": o["_id"]},
        {"$set": {"status": "return_requested", "return": ret}, "$push": {"status_history": _push_status("return_requested", f"Return requested: {P.RETURN_REASONS[reason_code]}")}},
    )
    return {"order_id": o["_id"], "return_id": ret["id"], "pickup_by": fmt_date(ret["pickup_by"]), "refund_note": "Your refund will be initiated once the pickup is done and the item passes a quality check."}


async def refund_status(user_id: str, order_id: str) -> dict:
    o = await _get_order(user_id, order_id)
    r = _refund_view(o)
    res: dict = {"order_id": o["_id"], "order_status": P.STATUS_LABELS[o["status"]], "payment_method": P.PAYMENT_LABELS[o["payment_method"]], "refund": r}
    if r:
        raw = o["refund"]
        res["overdue"] = r["status"] == "initiated" and now() > as_utc(raw["expected_by"])
    elif o["status"] in {"return_requested", "return_picked"}:
        res["note"] = "Refund will be initiated after the returned item is received and checked."
    elif o["status"] == "returned":
        res["note"] = "Return received."
    elif o["payment_method"] == "cod" and o["status"] == "cancelled":
        res["note"] = "COD order cancelled: no payment was collected, so no refund applies."
    else:
        res["note"] = "No refund has been initiated for this order."
    return res


# ---------- address / phone changes ----------

async def check_address_change(user_id: str, order_id: str, new_address: dict | None = None) -> dict:
    o = await _get_order(user_id, order_id)
    if o["status"] not in P.ADDRESS_CHANGE_STATUSES:
        raise ServiceError(f"The delivery address can only be changed before the order is shipped. This order is {P.STATUS_LABELS[o['status']].lower()}.", "not_allowed")
    if o.get("address_changes", 0) >= P.MAX_ADDRESS_CHANGES:
        raise ServiceError("The delivery address of an order can be changed only once, and that has already been used for this order.", "limit_reached")
    if new_address and new_address["city"].strip().lower() != o["hub"]["city"].strip().lower():
        raise ServiceError(f"The new address must be in the same city as the delivery hub ({o['hub']['city']}). To deliver elsewhere, please cancel this order and place a new one.", "different_city")
    return o


async def apply_address_change(user_id: str, order_id: str, address: dict) -> None:
    o = await check_address_change(user_id, order_id, address)
    await get_db().orders.update_one(
        {"_id": o["_id"]},
        {"$set": {"address": address}, "$inc": {"address_changes": 1}, "$push": {"status_history": {"status": o["status"], "label": P.STATUS_LABELS[o["status"]], "at": now(), "note": "Delivery address updated by customer."}}},
    )


async def check_phone_change(user_id: str, order_id: str) -> dict:
    o = await _get_order(user_id, order_id)
    if o["status"] not in P.PHONE_CHANGE_STATUSES:
        raise ServiceError(f"The contact number can only be changed while the order is on its way. This order is {P.STATUS_LABELS[o['status']].lower()}.", "not_allowed")
    if o.get("phone_changes", 0) >= P.MAX_PHONE_CHANGES:
        raise ServiceError(f"The contact number on an order can be changed at most {P.MAX_PHONE_CHANGES} times, and that limit has been reached.", "limit_reached")
    return o


async def apply_phone_change(user_id: str, order_id: str, phone: str) -> None:
    o = await check_phone_change(user_id, order_id)
    await get_db().orders.update_one(
        {"_id": o["_id"]},
        {"$set": {"contact_phone": phone}, "$inc": {"phone_changes": 1}, "$push": {"status_history": {"status": o["status"], "label": P.STATUS_LABELS[o["status"]], "at": now(), "note": "Delivery contact number updated by customer."}}},
    )


async def complete_refund(order_id: str) -> dict:
    """Simulates the bank/payment gateway confirming the credit."""
    o = await get_db().orders.find_one({"_id": order_id})
    if not o or not o.get("refund"):
        raise ServiceError("No refund on this order.", "not_found")
    await get_db().orders.update_one({"_id": order_id}, {"$set": {"refund.status": "completed", "payment_status": "refunded"}})
    return {"order_id": order_id, "refund": "completed"}


# ---------- simulation (dev tools; stands in for warehouse / courier systems) ----------

async def advance(order_id: str) -> dict:
    db = get_db()
    o = await db.orders.find_one({"_id": order_id})
    if not o:
        raise ServiceError("Order not found.", "not_found")
    s = o["status"]
    upd: dict = {}
    if s in P.ORDER_FLOW and s != "delivered":
        nxt = P.ORDER_FLOW[P.ORDER_FLOW.index(s) + 1]
        note = {"packed": "Seller has packed your item.", "shipped": "Shipped from the warehouse.", "at_hub": f"Arrived at {o['hub']['name']}.", "out_for_delivery": "Out for delivery.", "delivered": "Delivered."}[nxt]
        upd["status"] = nxt
        if nxt == "out_for_delivery":
            upd["delivery_partner"] = {"name": random.choice(PARTNER_NAMES), "phone": "9" + "".join(random.choices("0123456789", k=9))}
        if nxt == "delivered":
            upd["delivered_at"] = now()
            upd["on_hold"] = False
            upd["rescheduled"] = False
            if o["payment_method"] == "cod":
                upd["payment_status"] = "paid"
    elif s in P.RETURN_FLOW and s != "returned":
        nxt = P.RETURN_FLOW[P.RETURN_FLOW.index(s) + 1]
        upd["status"] = nxt
        note = "Return picked up from you." if nxt == "return_picked" else "Return received and verified. Refund initiated."
        if nxt == "returned":
            upd["refund"] = _new_refund(o, o["total"], "Return completed")
            upd["payment_status"] = "refund_initiated"
    else:
        raise ServiceError(f"Order is {s}; nothing to advance.", "terminal")
    await db.orders.update_one({"_id": order_id}, {"$set": upd, "$push": {"status_history": _push_status(upd["status"], note)}})
    return {"order_id": order_id, "status": upd["status"]}


async def delay(order_id: str, days: int = 3) -> dict:
    """Simulates a courier delay by pushing expected_delivery into the past."""
    db = get_db()
    o = await db.orders.find_one({"_id": order_id})
    if not o:
        raise ServiceError("Order not found.", "not_found")
    if o["status"] not in P.IN_TRANSIT_STATUSES:
        raise ServiceError(f"Order is {o['status']}; only active deliveries can be delayed.", "terminal")
    base = min(now(), as_utc(o["expected_delivery"]))
    new_expected = base - timedelta(days=days)
    await db.orders.update_one(
        {"_id": order_id},
        {
            "$set": {"expected_delivery": new_expected},
            "$push": {"status_history": _push_status(o["status"], f"Delivery delayed (expected date shifted to {fmt_date(new_expected)}).")},
        },
    )
    return {"order_id": order_id, "delayed": True, "expected_delivery": fmt_date(new_expected)}


async def hub_action(order_id: str, action: str, days: int = 2, note: str = "") -> dict:
    """Simulates a delivery hub holding, rescheduling, or cancelling an order."""
    db = get_db()
    o = await db.orders.find_one({"_id": order_id})
    if not o:
        raise ServiceError("Order not found.", "not_found")
    hub_name = o.get("hub", {}).get("name", "Delivery Hub")

    if action == "hold":
        if o["status"] not in P.IN_TRANSIT_STATUSES:
            raise ServiceError(f"Order is {o['status']}; only active deliveries can be held.", "terminal")
        msg = note.strip() or f"Order placed on hold at {hub_name}."
        await db.orders.update_one(
            {"_id": order_id},
            {"$set": {"on_hold": True}, "$push": {"status_history": _push_status(o["status"], msg)}},
        )
        return {"order_id": order_id, "action": "hold", "message": msg}

    if action == "reschedule":
        if o["status"] not in P.IN_TRANSIT_STATUSES:
            raise ServiceError(f"Order is {o['status']}; only active deliveries can be rescheduled.", "terminal")
        new_expected = now() + timedelta(days=max(1, days))
        msg = note.strip() or f"Delivery rescheduled by {hub_name} to {fmt_date(new_expected)}."
        await db.orders.update_one(
            {"_id": order_id},
            {
                "$set": {"expected_delivery": new_expected, "on_hold": False, "rescheduled": True},
                "$push": {"status_history": _push_status(o["status"], msg)},
            },
        )
        return {"order_id": order_id, "action": "reschedule", "expected_delivery": fmt_date(new_expected), "message": msg}

    if action == "cancel":
        if o["status"] not in P.IN_TRANSIT_STATUSES:
            raise ServiceError(f"Order is {o['status']}; cannot be cancelled by hub.", "terminal")
        upd: dict = {"status": "cancelled", "on_hold": False, "rescheduled": False}
        for i in o["items"]:
            await db.products.update_one({"_id": i["product_id"]}, {"$inc": {"stock": i["qty"]}})
        refund = None
        if o["payment_status"] == "paid":
            refund = _new_refund(o, o["total"], "Cancelled by delivery hub")
            upd["refund"] = refund
            upd["payment_status"] = "refund_initiated"
        msg = note.strip() or f"Order cancelled by {hub_name}." + (" Refund initiated." if refund else "")
        await db.orders.update_one(
            {"_id": order_id},
            {"$set": upd, "$push": {"status_history": _push_status("cancelled", msg)}},
        )
        return {"order_id": order_id, "action": "cancel", "message": msg}

    raise ServiceError(f"Unknown hub action: {action}", "invalid_action")
