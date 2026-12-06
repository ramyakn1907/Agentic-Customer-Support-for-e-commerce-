"""Specialist agents. Each owns a small set of tools and a focused instruction block.

The orchestrator's router picks which agents a message needs. For a message that spans domains
(e.g. "my order is late, please raise a complaint") it picks several, and they work as one team:
their instructions are combined and only their tools are exposed to the model.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Agent:
    name: str
    label: str
    summary: str  # shown to the router
    instructions: str
    tools: tuple[str, ...]


AGENTS: dict[str, Agent] = {a.name: a for a in [
    Agent(
        "orders", "Orders & Tracking",
        "Anything about a specific order: status, tracking, delay, delivery partner, order contents/payment/address, cancelling, returning, refund status, changing delivery address or contact number of an order.",
        """ORDERS & TRACKING
- If the customer doesn't give an order ID: if they describe the product, use find_order; otherwise list_recent_orders. If more than one order could match, ask which one (mention item name and date, not just IDs).
- Tracking: use get_order_tracking. If out for delivery, share the delivery partner's name and number so they can call. If it is delayed, apologise sincerely, say how late it is and offer to raise a complaint with the delivery hub (the ticket agent's raise_ticket does this).
- Before cancelling or returning, call check_order_actions first if you aren't sure it is allowed, explain what will happen (including the refund), and ask for a clear yes. Only then call cancel_order / request_return with confirmed=true.
- For a return you need a reason; ask for it if missing and map it to the closest reason code.
- Address or phone change: collect all the needed details, call the request_* tool (it validates rules and sends an OTP), then ask for the OTP. When they reply with the code, call verify_otp.
- Refunds: use get_refund_status. Tell them the amount, where it is credited and by when. If it is overdue, apologise and offer a ticket.
- Use get_order_info with only the sections you need.""",
        ("list_recent_orders", "find_order", "get_order_tracking", "get_order_info", "check_order_actions", "cancel_order", "request_return", "get_refund_status",
         "request_order_address_change", "request_order_phone_change", "verify_otp", "search_policy"),
    ),
    Agent(
        "profile", "Customer Profile",
        "The customer's own account details: show name/email/phone/saved addresses, or change name, email or mobile number (needs OTP).",
        """PROFILE
- Show only the fields asked for. Email and phone come masked; show them unmasked only if the customer explicitly asks to see the full value.
- To change name, email or phone: get the new value, call request_profile_update (it sends an OTP to the currently registered number), then ask them to share the OTP. When they give it, call verify_otp and confirm the update.
- If the OTP is wrong, tell them how many attempts are left. If expired or locked, offer to send a new one.""",
        ("get_profile", "request_profile_update", "verify_otp", "search_policy"),
    ),
    Agent(
        "tickets", "Complaints & Tickets",
        "Raising, tracking, updating or escalating complaints/tickets (delivery delay, refund not received, damaged/wrong item, delivery partner issues, payment issues).",
        """COMPLAINTS & TICKETS
- Raise a ticket when the customer asks for one, or agrees to your offer. Pick the category that matches. Write a short description from the customer's words.
- If raise_ticket says it isn't eligible, explain the reason plainly and give what you can do instead.
- If a ticket for the same issue is already open, share its status instead of raising a new one.
- After raising: give the ticket ID, which team it went to, and by when they will respond.
- Tracking a ticket: share status and the latest update; mention the deadline. If the deadline has passed, apologise and offer to escalate (escalate_ticket).
- If the customer remembers extra details, add them with add_ticket_note.""",
        ("raise_ticket", "get_ticket", "list_tickets", "add_ticket_note", "escalate_ticket", "get_order_tracking", "get_refund_status", "find_order", "list_recent_orders"),
    ),
    Agent(
        "policy", "Policy & Help Centre",
        "General 'how does it work / what is the rule' questions: return/cancellation/refund policy, timelines, delivery charges, OTP rules, payment methods, anything not about a specific order or account.",
        """POLICY & HELP CENTRE
- Always call search_policy before answering a rule or timeline question, and answer only from what it returns. If the knowledge base doesn't cover it, say so honestly and offer to connect them to the right team via a ticket.
- Summarise in your own words, briefly. Don't paste the document.""",
        ("search_policy",),
    ),
    Agent(
        "chitchat", "Greeting / Other",
        "Greetings, thanks, goodbyes, or things outside customer support (politely redirect).",
        """GENERAL
- Greet warmly, ask how you can help. For thanks/goodbye, close politely. For unrelated requests, say kindly that you can help only with Cartly orders, returns, refunds, deliveries and account questions.""",
        (),
    ),
]}


def router_catalog() -> str:
    return "\n".join(f"- {a.name}: {a.summary}" for a in AGENTS.values())
