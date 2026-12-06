"""Tools the support agents can call.

Design rules (data minimisation):
  * The customer's user_id is bound server-side; the model can never pass or change it.
  * Every tool returns the smallest useful payload. Bigger views are opt-in via `sections` / `fields`.
  * Tools that change something need `confirmed=true`, which the model may only set after the customer said yes.
  * Business rules are enforced by the service layer, not by the prompt.
"""
import json
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from ..services import accounts, orders, tickets
from ..services import policies as P
from ..services.common import ServiceError
from .rag import get_kb

ORDER_ID = {"type": "string", "description": "Order ID such as OD1000000001"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    handler: Callable[..., Awaitable[Any]]

    def schema(self) -> dict:
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}


class ToolBox:
    """All tools, bound to one authenticated customer."""

    def __init__(self, user_id: str):
        self.uid = user_id
        self.tools: dict[str, Tool] = {}
        self._register()

    def _add(self, name, description, props, required, handler):
        self.tools[name] = Tool(name, description, _obj(props, required), handler)

    # ------------------------------------------------------------------ registry
    def _register(self):
        a = self._add

        # ---------- policy knowledge (RAG) ----------
        a("search_policy",
          "Search Cartly's help documentation (cancellation, returns, refunds, delivery, address/phone changes, OTP, payments, tickets). "
          "Use for any question about rules, timelines or how something works. Returns up to 3 short passages.",
          {"query": {"type": "string", "description": "A focused search phrase, e.g. 'refund time for UPI'"}}, ["query"], self.search_policy)

        # ---------- orders ----------
        a("list_recent_orders",
          "List the customer's most recent orders in compact form (id, status, date, item names, total). Use to help the customer pick an order.",
          {"limit": {"type": "integer", "minimum": 1, "maximum": 10, "description": "Default 5"},
           "status": {"type": "string", "enum": list(P.STATUS_LABELS), "description": "Optional status filter"}}, [], self.list_recent_orders)
        a("find_order",
          "Find the customer's orders containing a product keyword (e.g. 'headphones'). Compact results.",
          {"keyword": {"type": "string"}}, ["keyword"], self.find_order)
        a("get_order_tracking",
          "Live tracking for one order: current status, expected/actual delivery date, whether it is delayed and by how many days, last few updates, "
          "hub, and the delivery partner's name and phone (only present when the order is out for delivery).",
          {"order_id": ORDER_ID}, ["order_id"], self.get_order_tracking)
        a("get_order_info",
          "Get ONLY the requested parts of one order. Always ask for the fewest sections you need.",
          {"order_id": ORDER_ID,
           "sections": {"type": "array", "items": {"type": "string", "enum": ["items", "payment", "address", "contact", "timeline", "return"]},
                        "description": "items=products and quantities; payment=method, amounts, refund; address=delivery address; contact=delivery phone; timeline=full status history; return=return request details"}},
          ["order_id", "sections"], self.get_order_info)
        a("check_order_actions",
          "Check what the customer can currently do with an order (cancel / return / change address / change phone) and, if not allowed, why.",
          {"order_id": ORDER_ID}, ["order_id"], self.check_order_actions)
        a("cancel_order",
          "Cancel an order. Rules are enforced automatically. Set confirmed=true ONLY after the customer has explicitly said yes to cancelling this order.",
          {"order_id": ORDER_ID, "reason": {"type": "string", "description": "Customer's reason"}, "confirmed": {"type": "boolean"}},
          ["order_id", "confirmed"], self.cancel_order)
        a("request_return",
          "Request a return for a delivered order. Set confirmed=true ONLY after the customer explicitly agreed.",
          {"order_id": ORDER_ID, "reason_code": {"type": "string", "enum": list(P.RETURN_REASONS), "description": "; ".join(f"{k}={v}" for k, v in P.RETURN_REASONS.items())},
           "comment": {"type": "string"}, "confirmed": {"type": "boolean"}}, ["order_id", "reason_code", "confirmed"], self.request_return)
        a("get_refund_status",
          "Refund details for an order: amount, where it is credited, status, expected date, and whether it is overdue.",
          {"order_id": ORDER_ID}, ["order_id"], self.get_refund_status)
        a("request_order_address_change",
          "Start changing the delivery address of an order. Validates the rules and sends an OTP to the customer's registered phone. "
          "The change is applied only after verify_otp succeeds. Collect line1, city, state and 6-digit pincode first.",
          {"order_id": ORDER_ID, "line1": {"type": "string"}, "city": {"type": "string"}, "state": {"type": "string"}, "pincode": {"type": "string"}},
          ["order_id", "line1", "city", "state", "pincode"], self.request_order_address_change)
        a("request_order_phone_change",
          "Start changing the delivery contact number of an order. Validates the rules and sends an OTP to the customer's registered phone. "
          "Applied only after verify_otp succeeds.",
          {"order_id": ORDER_ID, "new_phone": {"type": "string", "description": "10-digit mobile number"}}, ["order_id", "new_phone"], self.request_order_phone_change)

        # ---------- profile ----------
        a("get_profile",
          "Get the customer's profile. Request only the fields needed. Email and phone are masked unless unmask=true; "
          "set unmask=true only if the customer explicitly asks to see the full value.",
          {"fields": {"type": "array", "items": {"type": "string", "enum": ["name", "email", "phone", "member_since", "addresses"]}},
           "unmask": {"type": "boolean"}}, ["fields"], self.get_profile)
        a("request_profile_update",
          "Start updating the customer's name, email or phone. Validates the new value and sends an OTP to the currently registered phone. "
          "Applied only after verify_otp succeeds.",
          {"field": {"type": "string", "enum": ["name", "email", "phone"]}, "new_value": {"type": "string"}}, ["field", "new_value"], self.request_profile_update)
        a("verify_otp",
          "Verify the 6-digit OTP the customer typed and apply the pending change (profile update, order address or order phone). "
          "Call only with a code the customer just provided.",
          {"code": {"type": "string", "description": "6-digit OTP"}}, ["code"], self.verify_otp)

        # ---------- tickets ----------
        a("raise_ticket",
          "Raise a support ticket for an order and route it to the right team (delivery hub / refunds desk / quality team). "
          "Rules are enforced: delivery_delay needs an actually delayed order, refund_delay needs an overdue refund. Returns the existing ticket if one is already open.",
          {"order_id": ORDER_ID, "category": {"type": "string", "enum": list(P.TICKET_CATEGORIES), "description": "; ".join(f"{k}={v}" for k, v in P.TICKET_CATEGORIES.items())},
           "description": {"type": "string", "description": "One or two sentences about the problem in the customer's words"}},
          ["order_id", "category", "description"], self.raise_ticket)
        a("get_ticket",
          "Status of one ticket including the assigned team, deadline and the update history.",
          {"ticket_id": {"type": "string", "description": "e.g. TKT12345678"}}, ["ticket_id"], self.get_ticket)
        a("list_tickets",
          "List the customer's tickets in compact form (id, order, category, status, latest update).",
          {"order_id": ORDER_ID, "only_open": {"type": "boolean"}}, [], self.list_tickets)
        a("add_ticket_note",
          "Add extra information from the customer to an open ticket so the assigned team can see it.",
          {"ticket_id": {"type": "string"}, "message": {"type": "string"}}, ["ticket_id", "message"], self.add_ticket_note)
        a("escalate_ticket",
          "Escalate a ticket to the senior team. Allowed only once and only after the ticket's resolution time has passed.",
          {"ticket_id": {"type": "string"}}, ["ticket_id"], self.escalate_ticket)

    # ------------------------------------------------------------------ dispatch
    async def call(self, name: str, raw_args: str | dict) -> dict:
        tool = self.tools.get(name)
        if not tool:
            return {"error": f"Unknown tool {name}"}
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) and raw_args.strip() else (raw_args or {})
            return await tool.handler(**args)
        except ServiceError as e:
            return {"error": e.message}
        except TypeError as e:
            return {"error": f"Invalid arguments: {e}"}
        except Exception:  # noqa: BLE001
            import logging

            logging.getLogger("tools").exception("tool %s failed", name)
            return {"error": "Something went wrong on our side while fetching that. Please try again."}

    def schemas(self, names: set[str]) -> list[dict]:
        return [t.schema() for n, t in self.tools.items() if n in names]

    # ------------------------------------------------------------------ handlers
    async def search_policy(self, query: str):
        hits = get_kb().search(query, k=3)
        return {"passages": [{"topic": f"{h['source']} > {h['section']}", "text": h["content"]} for h in hits]} if hits else {"passages": [], "note": "No matching policy found."}

    async def list_recent_orders(self, limit: int = 5, status: str | None = None):
        rows = await orders.list_orders(self.uid, status=status, limit=min(limit, 10))
        return {"orders": [{"id": o["id"], "status": o["status_label"], "placed_on": o["placed_on"], "items": ", ".join(f"{i['name']} x{i['qty']}" for i in o["items"]), "total": o["total"], "delayed": o["delayed"]} for o in rows]}

    async def find_order(self, keyword: str):
        k = keyword.lower()
        rows = [o for o in await orders.list_orders(self.uid, limit=50) if any(k in i["name"].lower() for i in o["items"])]
        return {"orders": [{"id": o["id"], "status": o["status_label"], "placed_on": o["placed_on"], "items": ", ".join(i["name"] for i in o["items"])} for o in rows[:5]]}

    async def get_order_tracking(self, order_id: str):
        t = await orders.tracking(self.uid, order_id)
        return {k: v for k, v in t.items() if v not in (None, [], "")}

    async def get_order_info(self, order_id: str, sections: list[str]):
        d = await orders.detail(self.uid, order_id)
        out: dict = {"order_id": d["id"], "status": d["status_label"], "placed_on": d["placed_on"]}
        if "items" in sections:
            out["items"] = [{"name": i["name"], "qty": i["qty"], "price": i["price"]} for i in d["items"]]
        if "payment" in sections:
            out["payment"] = {"method": d["payment_method"], "status": d["payment_status"], "subtotal": d["subtotal"], "delivery_fee": d["delivery_fee"], "total": d["total"], "refund": d["refund"]}
        if "address" in sections:
            out["address"] = d["address"]
        if "contact" in sections:
            out["contact_phone"] = d["contact_phone"]
        if "timeline" in sections:
            out["timeline"] = d["timeline"]
        if "return" in sections:
            out["return"] = d["return"]
        return out

    async def check_order_actions(self, order_id: str):
        d = await orders.detail(self.uid, order_id)
        e = d["eligibility"]
        out = {"order_id": d["id"], "status": d["status_label"], "can_cancel": e["cancel"], "can_change_address": e["address_change"], "can_change_phone": e["phone_change"], "can_return": e["return"]}
        if not e["return"]:
            out["return_blocked_because"] = e["return_blocked_reason"]
        return out

    async def cancel_order(self, order_id: str, confirmed: bool, reason: str = ""):
        if not confirmed:
            return {"needs_confirmation": True, "message": "Ask the customer to confirm cancellation of this order, then call again with confirmed=true."}
        return await orders.cancel(self.uid, order_id, reason)

    async def request_return(self, order_id: str, reason_code: str, confirmed: bool, comment: str = ""):
        if not confirmed:
            return {"needs_confirmation": True, "message": "Ask the customer to confirm the return request, then call again with confirmed=true."}
        return await orders.request_return(self.uid, order_id, reason_code, comment)

    async def get_refund_status(self, order_id: str):
        r = await orders.refund_status(self.uid, order_id)
        return {k: v for k, v in r.items() if v is not None}

    async def request_order_address_change(self, order_id: str, line1: str, city: str, state: str, pincode: str):
        res = await accounts.request_otp(self.uid, "order_address", {"order_id": order_id.strip().upper(), "address": {"line1": line1, "city": city, "state": state, "pincode": pincode}})
        return {"otp_sent": True, **res, "next": "Ask the customer to share the OTP, then call verify_otp."}

    async def request_order_phone_change(self, order_id: str, new_phone: str):
        res = await accounts.request_otp(self.uid, "order_phone", {"order_id": order_id.strip().upper(), "phone": new_phone})
        return {"otp_sent": True, **res, "next": "Ask the customer to share the OTP, then call verify_otp."}

    async def get_profile(self, fields: list[str], unmask: bool = False):
        p = await accounts.profile_summary(self.uid, reveal=unmask)
        out = {f: p[f] for f in ("name", "email", "phone", "member_since") if f in fields}
        if "addresses" in fields:
            out["saved_addresses"] = await accounts.list_addresses(self.uid)
        return out

    async def request_profile_update(self, field: str, new_value: str):
        res = await accounts.request_otp(self.uid, "profile_update", {"field": field, "value": new_value})
        return {"otp_sent": True, **res, "next": "Ask the customer to share the OTP, then call verify_otp."}

    async def verify_otp(self, code: str):
        return await accounts.verify_otp(self.uid, code)

    async def raise_ticket(self, order_id: str, category: str, description: str):
        return await tickets.create(self.uid, order_id, category, description)

    async def get_ticket(self, ticket_id: str):
        return await tickets.get(self.uid, ticket_id)

    async def list_tickets(self, order_id: str | None = None, only_open: bool = False):
        rows = await tickets.list_for_user(self.uid, order_id, only_open)
        return {"tickets": [{k: t[k] for k in ("ticket_id", "order_id", "category", "status", "latest_update")} for t in rows]}

    async def add_ticket_note(self, ticket_id: str, message: str):
        t = await tickets.add_note(self.uid, ticket_id, message)
        return {"ticket_id": t["ticket_id"], "status": t["status"], "note_added": True}

    async def escalate_ticket(self, ticket_id: str):
        t = await tickets.escalate(self.uid, ticket_id)
        return {"ticket_id": t["ticket_id"], "status": t["status"], "resolution_expected_by": t["resolution_expected_by"], "escalated": True}
