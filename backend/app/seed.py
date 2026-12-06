"""Seed products, delivery hubs and a demo customer with orders in every state (for testing support flows)."""
from datetime import timedelta

from .db import get_db
from .security import hash_secret
from .services import policies as P
from .services.common import now

HUBS = [
    {"_id": "HUB-BLR-01", "name": "Bengaluru Central Hub", "city": "Bengaluru", "phone": "08045001001"},
    {"_id": "HUB-HYD-01", "name": "Hyderabad Gachibowli Hub", "city": "Hyderabad", "phone": "04045002002"},
    {"_id": "HUB-MUM-01", "name": "Mumbai Bhiwandi Hub", "city": "Mumbai", "phone": "02235003003"},
    {"_id": "HUB-DEL-01", "name": "Delhi Okhla Hub", "city": "Delhi", "phone": "01145004004"},
    {"_id": "HUB-CHE-01", "name": "Chennai Ambattur Hub", "city": "Chennai", "phone": "04445005005"},
]

# (id, name, brand, category, price, mrp, emoji, rating, stock, description, returnable, window)
PRODUCTS = [
    ("P001", "Wireless Bluetooth Headphones", "SoundCore", "Electronics", 2499, 4999, "🎧", 4.4, 40, "Over-ear headphones with 40-hour battery, deep bass and a built-in mic.", True, 7),
    ("P002", "Noise Cancelling Earbuds", "BoomPods", "Electronics", 3299, 5999, "🎧", 4.3, 55, "True wireless earbuds with active noise cancellation and a wireless charging case.", True, 7),
    ("P003", "Smartwatch Fit Pro", "Pulse", "Electronics", 3999, 7999, "⌚", 4.2, 30, "1.8-inch AMOLED display, heart-rate and SpO2 tracking, 7-day battery.", True, 7),
    ("P004", "20000 mAh Power Bank", "ChargeUp", "Electronics", 1799, 2999, "🔋", 4.5, 80, "Fast-charging power bank with dual USB-A and one USB-C port.", True, 7),
    ("P005", "Portable Bluetooth Speaker", "SoundCore", "Electronics", 1999, 3499, "🔊", 4.3, 60, "Waterproof speaker with 12-hour playtime and 360° sound.", True, 7),
    ("P006", "Mechanical Gaming Keyboard", "KeyForge", "Electronics", 2799, 4499, "⌨️", 4.4, 35, "RGB backlit mechanical keyboard with blue switches.", True, 7),
    ("P007", "Full HD Webcam", "ClearView", "Electronics", 1499, 2499, "📷", 4.1, 45, "1080p webcam with auto-focus and dual noise-reducing microphones.", True, 7),
    ("P008", "Wireless Gaming Mouse", "KeyForge", "Electronics", 1299, 2199, "🖱️", 4.3, 70, "Ergonomic wireless mouse with 16000 DPI sensor.", True, 7),
    ("P009", "Men's Cotton Casual Shirt", "UrbanLane", "Fashion", 799, 1799, "👔", 4.1, 120, "Slim-fit cotton shirt, available for everyday wear.", True, 10),
    ("P010", "Women's Printed Kurti", "Ethnica", "Fashion", 649, 1499, "👗", 4.2, 90, "Soft rayon kurti with a floral print and three-quarter sleeves.", True, 10),
    ("P011", "Running Shoes", "StrideX", "Fashion", 2199, 3999, "👟", 4.4, 65, "Lightweight breathable running shoes with cushioned sole.", True, 10),
    ("P012", "Unisex Hoodie", "UrbanLane", "Fashion", 1199, 2299, "🧥", 4.3, 85, "Fleece-lined cotton hoodie with kangaroo pocket.", True, 10),
    ("P013", "Leather Wallet", "CraftHide", "Fashion", 499, 999, "👛", 4.0, 150, "Genuine leather bi-fold wallet with RFID protection.", True, 10),
    ("P014", "Aviator Sunglasses", "ShadeCo", "Fashion", 899, 1999, "🕶️", 4.1, 100, "UV400 polarised aviator sunglasses with metal frame.", True, 10),
    ("P015", "Non-Stick Cookware Set (3 pc)", "HomeChef", "Home & Kitchen", 1899, 3299, "🍳", 4.2, 50, "Induction-friendly non-stick set: kadhai, fry pan and tawa.", True, 7),
    ("P016", "Stainless Steel Water Bottle 1L", "HydroMax", "Home & Kitchen", 449, 799, "🍶", 4.5, 200, "Double-wall vacuum insulated bottle, keeps drinks cold for 24 hours.", True, 7),
    ("P017", "Electric Kettle 1.5L", "HomeChef", "Home & Kitchen", 899, 1599, "🫖", 4.3, 75, "Auto shut-off stainless steel kettle with 1500W heating.", True, 7),
    ("P018", "Cotton Bedsheet Set (Double)", "SleepWell", "Home & Kitchen", 999, 2199, "🛏️", 4.2, 90, "300 thread count cotton bedsheet with two pillow covers.", True, 7),
    ("P019", "LED Desk Lamp", "BrightDay", "Home & Kitchen", 699, 1299, "💡", 4.2, 110, "Touch-control desk lamp with 3 colour modes and USB charging port.", True, 7),
    ("P020", "Robot Vacuum Cleaner", "CleanBot", "Home & Kitchen", 11999, 19999, "🤖", 4.0, 15, "Smart robot vacuum with app control and auto-recharge.", True, 7),
    ("P021", "Vitamin C Face Serum", "GlowLab", "Beauty", 399, 799, "🧴", 4.3, 140, "Brightening serum with 10% Vitamin C and hyaluronic acid.", False, 0),
    ("P022", "Sunscreen SPF 50", "GlowLab", "Beauty", 349, 599, "🧴", 4.4, 160, "Lightweight, non-greasy sunscreen with PA++++ protection.", False, 0),
    ("P023", "Beard Trimmer", "GroomPro", "Beauty", 1199, 2199, "🪒", 4.2, 80, "Cordless trimmer with 40 length settings and 60-minute runtime.", True, 7),
    ("P024", "Hair Dryer 2000W", "GroomPro", "Beauty", 999, 1899, "💇", 4.1, 70, "Ionic hair dryer with 3 heat settings and cool shot.", True, 7),
    ("P025", "Atomic Habits (Paperback)", "Penguin", "Books", 399, 599, "📘", 4.8, 300, "James Clear's guide to building good habits and breaking bad ones.", True, 7),
    ("P026", "The Psychology of Money", "Jaico", "Books", 299, 399, "📗", 4.7, 280, "Timeless lessons on wealth, greed and happiness by Morgan Housel.", True, 7),
    ("P027", "Yoga Mat 6mm", "FlexFit", "Sports", 599, 1299, "🧘", 4.3, 130, "Anti-skid, cushioned yoga mat with carry strap.", True, 7),
    ("P028", "Adjustable Dumbbell Set (20 kg)", "IronCore", "Sports", 2499, 3999, "🏋️", 4.4, 40, "Adjustable dumbbell set with rubber-coated plates.", True, 7),
    ("P029", "Badminton Racquet (Pair)", "SmashPro", "Sports", 1099, 1999, "🏸", 4.2, 95, "Lightweight aluminium racquets with 2 shuttlecocks and a cover.", True, 7),
    ("P030", "Backpack 30L", "TrailMate", "Fashion", 1299, 2499, "🎒", 4.4, 105, "Water-resistant laptop backpack with padded straps.", True, 10),
]

DEMO_EMAIL, DEMO_PASSWORD, DEMO_PHONE = "demo@cartly.com", "Demo@123", "9876543210"


def _order(oid, user_id, products, days_ago, status, expected_in_days, payment="upi", partner=None, delivered_days_ago=None, hub=HUBS[0], extra=None):
    t = now() - timedelta(days=days_ago)
    items = [{"product_id": p[0], "name": p[1], "price": p[4], "qty": q, "image": p[6], "returnable": p[10], "return_window_days": p[11]} for p, q in products]
    subtotal = sum(i["price"] * i["qty"] for i in items)
    fee = 0 if subtotal >= P.DELIVERY_FEE_THRESHOLD else P.DELIVERY_FEE
    flow = P.ORDER_FLOW[: P.ORDER_FLOW.index(status) + 1] if status in P.ORDER_FLOW else ["confirmed"]
    history = [{"status": s, "label": P.STATUS_LABELS[s], "at": t + timedelta(hours=10 * i), "note": ""} for i, s in enumerate(flow)]
    o = {
        "_id": oid,
        "user_id": user_id,
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": fee,
        "total": subtotal + fee,
        "payment_method": payment,
        "payment_status": "pending" if payment == "cod" and status != "delivered" else "paid",
        "status": status,
        "status_history": history,
        "address": {"line1": "Flat 402, Lotus Residency, MG Road", "city": hub["city"], "state": "Karnataka", "pincode": "560001"},
        "contact_phone": DEMO_PHONE,
        "address_changes": 0,
        "phone_changes": 0,
        "hub": {"id": hub["_id"], "name": hub["name"], "city": hub["city"], "phone": hub["phone"]},
        "delivery_partner": partner,
        "created_at": t,
        "expected_delivery": now() + timedelta(days=expected_in_days),
        "delivered_at": (now() - timedelta(days=delivered_days_ago)) if delivered_days_ago is not None else None,
        "return": None,
        "refund": None,
    }
    if extra:
        o.update(extra)
    return o


async def seed():
    db = get_db()
    if await db.products.count_documents({}) == 0:
        await db.products.insert_many(
            [
                {"_id": p[0], "name": p[1], "brand": p[2], "category": p[3], "price": p[4], "mrp": p[5], "image": p[6], "rating": p[7], "stock": p[8], "description": p[9], "returnable": p[10], "return_window_days": p[11]}
                for p in PRODUCTS
            ]
        )
    if await db.hubs.count_documents({}) == 0:
        await db.hubs.insert_many(HUBS)

    if await db.users.find_one({"email": DEMO_EMAIL}):
        return
    uid = "UDEMO001"
    await db.users.insert_one(
        {
            "_id": uid,
            "name": "Demo Customer",
            "email": DEMO_EMAIL,
            "phone": DEMO_PHONE,
            "password_hash": hash_secret(DEMO_PASSWORD),
            "addresses": [
                {"id": "ADEMO1", "label": "Home", "name": "Demo Customer", "phone": DEMO_PHONE, "line1": "Flat 402, Lotus Residency, MG Road", "city": "Bengaluru", "state": "Karnataka", "pincode": "560001"},
                {"id": "ADEMO2", "label": "Office", "name": "Demo Customer", "phone": DEMO_PHONE, "line1": "3rd Floor, Tech Park, Whitefield", "city": "Bengaluru", "state": "Karnataka", "pincode": "560066"},
            ],
            "cart": [],
            "created_at": now() - timedelta(days=90),
        }
    )
    by_id = {p[0]: p for p in PRODUCTS}
    card_refund_overdue = {
        "id": "RF55500001",
        "amount": 3299,
        "method": "card",
        "reason": "Order cancelled",
        "status": "initiated",
        "initiated_at": now() - timedelta(days=11),
        "expected_by": now() - timedelta(days=4),
    }
    orders = [
        # Delayed: should have arrived 3 days ago, still at the hub.
        _order("OD1000000001", uid, [(by_id["P003"], 1)], 9, "at_hub", -3),
        # Out for delivery today with a partner assigned.
        _order("OD1000000002", uid, [(by_id["P016"], 2), (by_id["P025"], 1)], 4, "out_for_delivery", 0, partner={"name": "Ravi Kumar", "phone": "9845012345"}),
        # Delivered 2 days ago: inside the return window.
        _order("OD1000000003", uid, [(by_id["P001"], 1)], 7, "delivered", 0, delivered_days_ago=2),
        # Delivered 25 days ago: return window over.
        _order("OD1000000004", uid, [(by_id["P011"], 1)], 30, "delivered", 0, payment="card", delivered_days_ago=25),
        # Just placed, prepaid: can be cancelled / address changed.
        _order("OD1000000005", uid, [(by_id["P004"], 1), (by_id["P019"], 1)], 0, "confirmed", 5),
        # Just placed, COD.
        _order("OD1000000006", uid, [(by_id["P012"], 1)], 0, "packed", 4, payment="cod"),
        # Cancelled earlier; card refund overdue by 4 days.
        _order("OD1000000007", uid, [(by_id["P002"], 1)], 12, "cancelled", 0, payment="card", extra={"refund": card_refund_overdue, "payment_status": "refund_initiated"}),
        # Delivered perishable/beauty item: not returnable.
        _order("OD1000000008", uid, [(by_id["P021"], 2)], 6, "delivered", 0, delivered_days_ago=1),
    ]
    orders[6]["status_history"].append({"status": "cancelled", "label": "Cancelled", "at": now() - timedelta(days=12), "note": "Cancelled by customer."})
    await db.orders.insert_many(orders)
