from datetime import timedelta

from ..db import get_db
from . import orders, policies as P
from .common import ServiceError, as_utc, fmt_dt, new_id, now

OPEN_STATES = {"open", "assigned", "in_progress"}


def _team_for(category: str, order: dict) -> str:
    if category in {"delivery_delay", "delivery_partner"}:
        return order["hub"]["name"]
    if category in {"refund_delay", "payment_issue"}:
        return "Payments & Refunds Desk"
    return "Quality & Returns Team"


def view(t: dict, full: bool = False) -> dict:
    out = {
        "ticket_id": t["_id"],
        "order_id": t["order_id"],
        "category": P.TICKET_CATEGORIES[t["category"]],
        "status": t["status"],
        "assigned_to": t["assigned_to"],
        "raised_on": fmt_dt(t["created_at"]),
        "resolution_expected_by": fmt_dt(t["sla_due"]) if t["status"] in OPEN_STATES else None,
        "sla_breached": t["status"] in OPEN_STATES and now() > as_utc(t["sla_due"]),
        "latest_update": (t["updates"][-1]["message"] if t["updates"] else None),
    }
    if full:
        out["description"] = t["description"]
        out["updates"] = [{"at": fmt_dt(u["at"]), "by": u["by"], "message": u["message"]} for u in t["updates"]]
    return out


async def create(user_id: str, order_id: str, category: str, description: str) -> dict:
    db = get_db()
    if category not in P.TICKET_CATEGORIES:
        raise ServiceError("Unknown ticket category. Use one of: " + ", ".join(P.TICKET_CATEGORIES), "bad_category")
    o = await orders._get_order(user_id, order_id)

    # Only raise what the facts support.
    if category == "delivery_delay" and not orders.is_delayed(o):
        raise ServiceError("This order is not delayed yet, so a delay ticket can't be raised. I can share its expected delivery date instead.", "not_eligible")
    if category == "refund_delay":
        r = o.get("refund")
        if not r:
            raise ServiceError("No refund has been initiated for this order, so there is nothing to escalate.", "not_eligible")
        if r["status"] != "completed" and now() <= as_utc(r["expected_by"]):
            raise ServiceError(f"The refund is still within its expected timeline (by {orders.fmt_date(r['expected_by'])}). A ticket can be raised if it hasn't arrived after that date.", "not_eligible")

    existing = await db.tickets.find_one({"user_id": user_id, "order_id": o["_id"], "category": category, "status": {"$in": list(OPEN_STATES)}})
    if existing:
        return {**view(existing), "already_open": True}

    t = now()
    hours = P.TICKET_SLA_HOURS.get(category, P.DEFAULT_TICKET_SLA_HOURS)
    team = _team_for(category, o)
    ticket = {
        "_id": new_id("TKT", 8),
        "user_id": user_id,
        "order_id": o["_id"],
        "category": category,
        "description": description.strip()[:500] or P.TICKET_CATEGORIES[category],
        "status": "assigned",
        "assigned_to": team,
        "created_at": t,
        "sla_due": t + timedelta(hours=hours),
        "updates": [{"at": t, "by": "System", "message": f"Ticket raised and assigned to {team}."}],
    }
    await db.tickets.insert_one(ticket)
    return {**view(ticket), "already_open": False}


async def get(user_id: str, ticket_id: str) -> dict:
    t = await get_db().tickets.find_one({"_id": ticket_id.strip().upper(), "user_id": user_id})
    if not t:
        raise ServiceError(f"I couldn't find ticket {ticket_id} on your account.", "not_found")
    return view(t, full=True)


async def list_for_user(user_id: str, order_id: str | None = None, only_open: bool = False) -> list[dict]:
    q: dict = {"user_id": user_id}
    if order_id:
        q["order_id"] = order_id.strip().upper()
    if only_open:
        q["status"] = {"$in": list(OPEN_STATES)}
    rows = await get_db().tickets.find(q).sort("created_at", -1).to_list(20)
    return [view(t) for t in rows]


async def add_note(user_id: str, ticket_id: str, message: str) -> dict:
    """Customer adds information to an open ticket."""
    db = get_db()
    t = await db.tickets.find_one({"_id": ticket_id.strip().upper(), "user_id": user_id})
    if not t:
        raise ServiceError("Ticket not found.", "not_found")
    if t["status"] not in OPEN_STATES:
        raise ServiceError("This ticket is already closed. I can raise a new one if the problem continues.", "closed")
    await db.tickets.update_one({"_id": t["_id"]}, {"$push": {"updates": {"at": now(), "by": "Customer", "message": message.strip()[:500]}}})
    return await get(user_id, ticket_id)


async def escalate(user_id: str, ticket_id: str) -> dict:
    """Customer asks for urgent attention on a ticket that has crossed its SLA."""
    db = get_db()
    t = await db.tickets.find_one({"_id": ticket_id.strip().upper(), "user_id": user_id})
    if not t:
        raise ServiceError("Ticket not found.", "not_found")
    if t["status"] not in OPEN_STATES:
        raise ServiceError("This ticket is already closed.", "closed")
    if now() <= as_utc(t["sla_due"]):
        raise ServiceError(f"This ticket is still within its resolution time (by {fmt_dt(t['sla_due'])}). If it isn't resolved by then, I can escalate it.", "not_eligible")
    if t.get("escalated"):
        raise ServiceError("This ticket has already been escalated and a senior agent is on it.", "already_escalated")
    await db.tickets.update_one(
        {"_id": t["_id"]},
        {"$set": {"escalated": True, "sla_due": now() + timedelta(hours=12)}, "$push": {"updates": {"at": now(), "by": "System", "message": "Escalated to the senior support team. Resolution expected within 12 hours."}}},
    )
    return await get(user_id, ticket_id)


# ---------- simulation (the hub / support team side) ----------

async def staff_update(ticket_id: str, message: str, status: str | None = None) -> dict:
    db = get_db()
    t = await db.tickets.find_one({"_id": ticket_id})
    if not t:
        raise ServiceError("Ticket not found.", "not_found")
    upd: dict = {}
    if status:
        upd["status"] = status
    await db.tickets.update_one({"_id": ticket_id}, {"$set": upd, "$push": {"updates": {"at": now(), "by": t["assigned_to"], "message": message}}} if upd else {"$push": {"updates": {"at": now(), "by": t["assigned_to"], "message": message}}})
    return {"ok": True}


async def hub_action(ticket_id: str, action: str, days: int = 2, message: str | None = None) -> dict:
    from . import orders

    t = await get_db().tickets.find_one({"_id": ticket_id})
    if not t:
        raise ServiceError("Ticket not found.", "not_found")
    res = await orders.hub_action(t["order_id"], action, days=days, note=message or "")
    ticket_status = "resolved" if action == "cancel" else "in_progress"
    await staff_update(ticket_id, (message or "").strip() or res["message"], ticket_status)
    return {**res, "ticket_status": ticket_status}
