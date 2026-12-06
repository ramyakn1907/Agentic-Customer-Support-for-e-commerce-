import contextvars
import random
import re
from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from ..config import get_settings
from ..db import get_db
from ..security import create_token, hash_secret, verify_secret
from . import policies
from .common import ServiceError, as_utc, mask_email, mask_phone, new_id, now

# Simulated SMS inbox for the current request (no real SMS gateway). Only filled in dev mode.
sms_outbox: contextvars.ContextVar[list | None] = contextvars.ContextVar("sms_outbox", default=None)

PHONE_RE = re.compile(r"^[6-9]\d{9}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def public_user(u: dict) -> dict:
    return {
        "id": u["_id"],
        "name": u["name"],
        "email": u["email"],
        "phone": u["phone"],
        "addresses": u.get("addresses", []),
    }


def _validate_phone(phone: str) -> str:
    phone = re.sub(r"[\s\-+]|^91", "", phone.strip()) if len(phone.strip()) > 10 else phone.strip()
    if not PHONE_RE.match(phone):
        raise ServiceError("Please enter a valid 10-digit Indian mobile number.", "invalid_phone")
    return phone


async def register(name: str, email: str, phone: str, password: str) -> dict:
    name, email = name.strip(), email.strip().lower()
    if len(name) < 2:
        raise ServiceError("Please enter your full name.", "invalid_name")
    if not EMAIL_RE.match(email):
        raise ServiceError("Please enter a valid email address.", "invalid_email")
    phone = _validate_phone(phone)
    if len(password) < 6:
        raise ServiceError("Password must be at least 6 characters.", "weak_password")
    user = {
        "_id": new_id("U", 8),
        "name": name,
        "email": email,
        "phone": phone,
        "password_hash": hash_secret(password),
        "addresses": [],
        "cart": [],
        "created_at": now(),
    }
    try:
        await get_db().users.insert_one(user)
    except DuplicateKeyError:
        raise ServiceError("An account with this email or phone number already exists.", "duplicate")
    return {"token": create_token(user["_id"]), "user": public_user(user)}


async def login(email: str, password: str) -> dict:
    user = await get_db().users.find_one({"email": email.strip().lower()})
    if not user or not verify_secret(password, user["password_hash"]):
        raise ServiceError("Incorrect email or password.", "bad_credentials")
    return {"token": create_token(user["_id"]), "user": public_user(user)}


async def add_address(user_id: str, label: str, name: str, phone: str, line1: str, city: str, state: str, pincode: str) -> dict:
    if not re.match(r"^\d{6}$", pincode):
        raise ServiceError("Pincode must be 6 digits.", "invalid_pincode")
    addr = {
        "id": new_id("A", 6),
        "label": label or "Home",
        "name": name,
        "phone": _validate_phone(phone),
        "line1": line1.strip(),
        "city": city.strip(),
        "state": state.strip(),
        "pincode": pincode,
    }
    await get_db().users.update_one({"_id": user_id}, {"$push": {"addresses": addr}})
    return addr


async def delete_address(user_id: str, address_id: str) -> None:
    await get_db().users.update_one({"_id": user_id}, {"$pull": {"addresses": {"id": address_id}}})


# ---------- Customer-facing profile views (minimal, masked) ----------

async def profile_summary(user_id: str, reveal: bool = False) -> dict:
    u = await get_db().users.find_one({"_id": user_id}, {"password_hash": 0, "cart": 0})
    if not u:
        raise ServiceError("Account not found.", "not_found")
    return {
        "name": u["name"],
        "email": u["email"] if reveal else mask_email(u["email"]),
        "phone": u["phone"] if reveal else mask_phone(u["phone"]),
        "member_since": u["created_at"].strftime("%d %b %Y"),
        "saved_addresses": len(u.get("addresses", [])),
    }


async def list_addresses(user_id: str) -> list[dict]:
    u = await get_db().users.find_one({"_id": user_id}, {"addresses": 1})
    return [
        {"id": a["id"], "label": a["label"], "line1": a["line1"], "city": a["city"], "pincode": a["pincode"]}
        for a in (u or {}).get("addresses", [])
    ]


# ---------- OTP: profile / order-detail changes ----------

PURPOSES = {"profile_update", "order_address", "order_phone"}


async def request_otp(user_id: str, purpose: str, payload: dict) -> dict:
    """Validate the requested change, then send an OTP to the phone number registered on the account."""
    from . import orders  # local import: orders depends on this module's errors only

    if purpose not in PURPOSES:
        raise ServiceError("Unsupported verification request.", "bad_purpose")
    db = get_db()
    user = await db.users.find_one({"_id": user_id})

    # Pre-check so the customer is told "no" before an OTP is wasted.
    if purpose == "profile_update":
        field, value = payload.get("field"), (payload.get("value") or "").strip()
        if field not in policies.PROFILE_EDITABLE_FIELDS:
            raise ServiceError("You can update only your name, email or phone number.", "bad_field")
        payload = {"field": field, "value": await _clean_profile_value(user_id, field, value)}
    elif purpose == "order_phone":
        payload = {"order_id": payload["order_id"], "phone": _validate_phone(payload["phone"])}
        await orders.check_phone_change(user_id, payload["order_id"])
    elif purpose == "order_address":
        payload = {"order_id": payload["order_id"], "address": orders.clean_address(payload["address"])}
        await orders.check_address_change(user_id, payload["order_id"], payload["address"])

    code = f"{random.randint(0, 999999):06d}"
    await db.otps.delete_many({"user_id": user_id})
    await db.otps.insert_one(
        {
            "user_id": user_id,
            "purpose": purpose,
            "payload": payload,
            "code_hash": hash_secret(code),
            "attempts": 0,
            "expires_at": now() + timedelta(minutes=policies.OTP_TTL_MINUTES),
        }
    )
    box = sms_outbox.get()
    if get_settings().dev_mode and box is not None:
        box.append({"to": mask_phone(user["phone"]), "text": f"{code} is your Cartly verification code. Valid for {policies.OTP_TTL_MINUTES} minutes. Do not share it with anyone."})
    return {"sent_to": mask_phone(user["phone"]), "valid_minutes": policies.OTP_TTL_MINUTES}


async def verify_otp(user_id: str, code: str) -> dict:
    from . import orders

    db = get_db()
    rec = await db.otps.find_one({"user_id": user_id})
    if not rec:
        raise ServiceError("There is no pending verification. Please start the request again.", "no_otp")
    if as_utc(rec["expires_at"]) < now():
        await db.otps.delete_one({"_id": rec["_id"]})
        raise ServiceError("This OTP has expired. Please request a new one.", "otp_expired")
    if not verify_secret(code.strip(), rec["code_hash"]):
        attempts = rec["attempts"] + 1
        if attempts >= policies.OTP_MAX_ATTEMPTS:
            await db.otps.delete_one({"_id": rec["_id"]})
            raise ServiceError("Too many incorrect attempts. Please request a new OTP.", "otp_locked")
        await db.otps.update_one({"_id": rec["_id"]}, {"$set": {"attempts": attempts}})
        left = policies.OTP_MAX_ATTEMPTS - attempts
        raise ServiceError(f"Incorrect OTP. {left} attempt(s) left.", "otp_wrong")

    await db.otps.delete_one({"_id": rec["_id"]})
    p, payload = rec["purpose"], rec["payload"]
    if p == "profile_update":
        await db.users.update_one({"_id": user_id}, {"$set": {payload["field"]: payload["value"]}})
        return {"verified": True, "applied": f"Your {payload['field']} has been updated."}
    if p == "order_phone":
        await orders.apply_phone_change(user_id, payload["order_id"], payload["phone"])
        return {"verified": True, "applied": f"Contact number for order {payload['order_id']} has been updated."}
    if p == "order_address":
        await orders.apply_address_change(user_id, payload["order_id"], payload["address"])
        return {"verified": True, "applied": f"Delivery address for order {payload['order_id']} has been updated."}
    raise ServiceError("Unsupported verification request.", "bad_purpose")


async def _clean_profile_value(user_id: str, field: str, value: str) -> str:
    db = get_db()
    if field == "name":
        if len(value) < 2:
            raise ServiceError("Please provide a valid name.", "invalid_name")
        return value
    if field == "email":
        value = value.lower()
        if not EMAIL_RE.match(value):
            raise ServiceError("That doesn't look like a valid email address.", "invalid_email")
        if await db.users.find_one({"email": value, "_id": {"$ne": user_id}}):
            raise ServiceError("This email is already linked to another account.", "duplicate")
        return value
    value = _validate_phone(value)
    if await db.users.find_one({"phone": value, "_id": {"$ne": user_id}}):
        raise ServiceError("This phone number is already linked to another account.", "duplicate")
    return value
