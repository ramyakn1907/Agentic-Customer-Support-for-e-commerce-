"""Support rules as code. support_docs/ describes the same rules in words for the RAG agent.

Keep the two in sync: if you change a number here, change it in the docs too.
"""

ORDER_FLOW = ["confirmed", "packed", "shipped", "at_hub", "out_for_delivery", "delivered"]
RETURN_FLOW = ["return_requested", "return_picked", "returned"]

STATUS_LABELS = {
    "confirmed": "Order Confirmed",
    "packed": "Packed",
    "shipped": "Shipped",
    "at_hub": "Reached Delivery Hub",
    "out_for_delivery": "Out for Delivery",
    "delivered": "Delivered",
    "cancelled": "Cancelled",
    "return_requested": "Return Requested",
    "return_picked": "Return Picked Up",
    "returned": "Returned",
}

# Cancellation: free cancellation until the order is shipped.
CANCELLABLE_STATUSES = {"confirmed", "packed"}

# Delivery address: may change before dispatch, once per order, within the same delivery hub area.
ADDRESS_CHANGE_STATUSES = {"confirmed", "packed"}
MAX_ADDRESS_CHANGES = 1

# Contact number on an order: may change until the order is delivered, at most twice.
PHONE_CHANGE_STATUSES = {"confirmed", "packed", "shipped", "at_hub", "out_for_delivery"}
MAX_PHONE_CHANGES = 2

# Statuses where a delivery is still pending (used for delay detection).
IN_TRANSIT_STATUSES = {"confirmed", "packed", "shipped", "at_hub", "out_for_delivery"}

RETURN_REASONS = {
    "damaged": "Product arrived damaged",
    "defective": "Product is defective / not working",
    "wrong_item": "Received a different item",
    "missing_parts": "Parts or accessories missing",
    "not_as_described": "Product not as described",
    "size_fit": "Size or fit issue",
    "changed_mind": "No longer needed",
}

# Refund timelines (calendar days) after a refund is initiated.
REFUND_DAYS = {"upi": 2, "card": 7, "netbanking": 7, "wallet": 0, "cod": 0}
PAYMENT_LABELS = {
    "upi": "UPI",
    "card": "Credit/Debit Card",
    "netbanking": "Net Banking",
    "wallet": "Cartly Wallet",
    "cod": "Cash on Delivery",
}

TICKET_CATEGORIES = {
    "delivery_delay": "Delivery delayed",
    "refund_delay": "Refund not received",
    "damaged_item": "Damaged / defective item",
    "wrong_item": "Wrong item received",
    "delivery_partner": "Delivery partner issue",
    "payment_issue": "Payment issue",
    "other": "Other",
}
# Hours the assigned team has to resolve each ticket category.
TICKET_SLA_HOURS = {"delivery_delay": 24, "refund_delay": 48, "delivery_partner": 24}
DEFAULT_TICKET_SLA_HOURS = 48

OTP_TTL_MINUTES = 5
OTP_MAX_ATTEMPTS = 3
PROFILE_EDITABLE_FIELDS = {"name", "email", "phone"}

DELIVERY_FEE_THRESHOLD = 499
DELIVERY_FEE = 40
