import re

from ..db import get_db
from .common import ServiceError


def card(p: dict) -> dict:
    return {
        "id": p["_id"],
        "name": p["name"],
        "brand": p.get("brand"),
        "category": p["category"],
        "price": p["price"],
        "mrp": p["mrp"],
        "image": p["image"],
        "rating": p.get("rating"),
        "stock": p["stock"],
    }


async def search(q: str = "", category: str = "", sort: str = "relevance", limit: int = 40) -> list[dict]:
    query: dict = {}
    if category:
        query["category"] = {"$regex": f"^{re.escape(category)}$", "$options": "i"}
    terms = [t for t in re.split(r"\s+", q.strip()) if t]
    if terms:
        query["$and"] = [
            {
                "$or": [
                    {"name": {"$regex": re.escape(t), "$options": "i"}},
                    {"brand": {"$regex": re.escape(t), "$options": "i"}},
                    {"category": {"$regex": re.escape(t), "$options": "i"}},
                    {"description": {"$regex": re.escape(t), "$options": "i"}},
                ]
            }
            for t in terms
        ]
    cur = get_db().products.find(query)
    items = await cur.to_list(None)
    if sort == "price_asc":
        items.sort(key=lambda p: p["price"])
    elif sort == "price_desc":
        items.sort(key=lambda p: -p["price"])
    elif sort == "rating":
        items.sort(key=lambda p: -(p.get("rating") or 0))
    return [card(p) for p in items[:limit]]


async def categories() -> list[str]:
    return sorted(await get_db().products.distinct("category"))


async def get_product(product_id: str) -> dict:
    p = await get_db().products.find_one({"_id": product_id})
    if not p:
        raise ServiceError("Product not found.", "not_found")
    return {**card(p), "description": p["description"], "returnable": p.get("returnable", True), "return_window_days": p.get("return_window_days", 7)}


# ---------- Cart (stored on the user document) ----------

async def cart_view(user_id: str) -> dict:
    db = get_db()
    user = await db.users.find_one({"_id": user_id}, {"cart": 1})
    lines, subtotal = [], 0
    for item in user.get("cart", []):
        p = await db.products.find_one({"_id": item["product_id"]})
        if not p:
            continue
        qty = min(item["qty"], p["stock"]) if p["stock"] else 0
        lines.append({**card(p), "qty": qty, "line_total": qty * p["price"]})
        subtotal += qty * p["price"]
    from .policies import DELIVERY_FEE, DELIVERY_FEE_THRESHOLD

    fee = 0 if subtotal == 0 or subtotal >= DELIVERY_FEE_THRESHOLD else DELIVERY_FEE
    return {"items": lines, "subtotal": subtotal, "delivery_fee": fee, "total": subtotal + fee, "count": sum(l["qty"] for l in lines)}


async def cart_set(user_id: str, product_id: str, qty: int) -> dict:
    db = get_db()
    p = await db.products.find_one({"_id": product_id})
    if not p:
        raise ServiceError("Product not found.", "not_found")
    user = await db.users.find_one({"_id": user_id}, {"cart": 1})
    cart = [i for i in user.get("cart", []) if i["product_id"] != product_id]
    if qty > 0:
        if p["stock"] <= 0:
            raise ServiceError("Sorry, this product is out of stock.", "out_of_stock")
        cart.append({"product_id": product_id, "qty": min(qty, p["stock"], 10)})
    await db.users.update_one({"_id": user_id}, {"$set": {"cart": cart}})
    return await cart_view(user_id)
