from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..security import current_user
from ..services import accounts, catalog, orders, tickets
from ..services import policies as P

router = APIRouter(prefix="/api")


# ---------- auth ----------
class RegisterIn(BaseModel):
    name: str
    email: str
    phone: str
    password: str


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/register")
async def register(b: RegisterIn):
    return await accounts.register(b.name, b.email, b.phone, b.password)


@router.post("/auth/login")
async def login(b: LoginIn):
    return await accounts.login(b.email, b.password)


@router.get("/me")
async def me(user=Depends(current_user)):
    return accounts.public_user(user)


# ---------- profile & OTP ----------
class OtpRequestIn(BaseModel):
    purpose: str
    payload: dict


class OtpVerifyIn(BaseModel):
    code: str


@router.post("/me/otp/request")
async def otp_request(b: OtpRequestIn, user=Depends(current_user)):
    outbox: list = []
    tok = accounts.sms_outbox.set(outbox)  # dev mode: the "SMS" is returned so the UI can display it
    try:
        res = await accounts.request_otp(user["_id"], b.purpose, b.payload)
    finally:
        accounts.sms_outbox.reset(tok)
    return {**res, "sms": outbox}


@router.post("/me/otp/verify")
async def otp_verify(b: OtpVerifyIn, user=Depends(current_user)):
    res = await accounts.verify_otp(user["_id"], b.code)
    from ..db import get_db

    u = await get_db().users.find_one({"_id": user["_id"]}, {"password_hash": 0})
    return {**res, "user": accounts.public_user(u)}


class AddressIn(BaseModel):
    label: str = "Home"
    name: str
    phone: str
    line1: str
    city: str
    state: str
    pincode: str


@router.post("/me/addresses")
async def add_address(b: AddressIn, user=Depends(current_user)):
    return await accounts.add_address(user["_id"], **b.model_dump())


@router.delete("/me/addresses/{address_id}")
async def del_address(address_id: str, user=Depends(current_user)):
    await accounts.delete_address(user["_id"], address_id)
    return {"ok": True}


# ---------- catalog & cart ----------
@router.get("/products")
async def products(q: str = "", category: str = "", sort: str = "relevance"):
    return await catalog.search(q, category, sort)


@router.get("/categories")
async def categories():
    return await catalog.categories()


@router.get("/products/{product_id}")
async def product(product_id: str):
    return await catalog.get_product(product_id)


class CartSetIn(BaseModel):
    product_id: str
    qty: int = Field(ge=0, le=10)


@router.get("/cart")
async def cart(user=Depends(current_user)):
    return await catalog.cart_view(user["_id"])


@router.put("/cart")
async def cart_set(b: CartSetIn, user=Depends(current_user)):
    return await catalog.cart_set(user["_id"], b.product_id, b.qty)


# ---------- orders ----------
class PlaceIn(BaseModel):
    address_id: str
    payment_method: str


class CancelIn(BaseModel):
    reason: str = ""


class ReturnIn(BaseModel):
    reason: str
    comment: str = ""


@router.post("/orders")
async def place(b: PlaceIn, user=Depends(current_user)):
    return await orders.place_order(user["_id"], b.address_id, b.payment_method)


@router.get("/orders")
async def my_orders(user=Depends(current_user)):
    return await orders.list_orders(user["_id"], limit=50)


@router.get("/orders/{order_id}")
async def order_detail(order_id: str, user=Depends(current_user)):
    return await orders.detail(user["_id"], order_id)


@router.post("/orders/{order_id}/cancel")
async def cancel(order_id: str, b: CancelIn, user=Depends(current_user)):
    return await orders.cancel(user["_id"], order_id, b.reason)


@router.post("/orders/{order_id}/return")
async def ret(order_id: str, b: ReturnIn, user=Depends(current_user)):
    return await orders.request_return(user["_id"], order_id, b.reason, b.comment)


@router.get("/return-reasons")
async def return_reasons():
    return P.RETURN_REASONS


# ---------- tickets ----------
@router.get("/tickets")
async def my_tickets(user=Depends(current_user)):
    return await tickets.list_for_user(user["_id"])


@router.get("/tickets/{ticket_id}")
async def ticket(ticket_id: str, user=Depends(current_user)):
    return await tickets.get(user["_id"], ticket_id)


# ---------- dev simulation (stands in for warehouse / courier / hub systems) ----------
dev = APIRouter(prefix="/api/dev", tags=["dev"])


@dev.post("/orders/{order_id}/advance")
async def dev_advance(order_id: str):
    return await orders.advance(order_id)


@dev.post("/orders/{order_id}/delay")
async def dev_delay(order_id: str):
    return await orders.delay(order_id)


@dev.post("/orders/{order_id}/complete-refund")
async def dev_complete_refund(order_id: str):
    return await orders.complete_refund(order_id)


class StaffUpdateIn(BaseModel):
    message: str
    status: str | None = None


@dev.post("/tickets/{ticket_id}/update")
async def dev_ticket_update(ticket_id: str, b: StaffUpdateIn):
    return await tickets.staff_update(ticket_id, b.message, b.status)


class HubActionIn(BaseModel):
    action: str
    days: int = 2
    message: str | None = None


@dev.post("/tickets/{ticket_id}/hub-action")
async def dev_ticket_hub_action(ticket_id: str, b: HubActionIn):
    return await tickets.hub_action(ticket_id, b.action, b.days, b.message)
