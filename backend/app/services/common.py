import random
import string
from datetime import datetime, timezone


class ServiceError(Exception):
    """A business-rule violation. The message is safe to show to customers."""

    def __init__(self, message: str, code: str = "not_allowed"):
        super().__init__(message)
        self.message = message
        self.code = code


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def new_id(prefix: str, digits: int = 10) -> str:
    return prefix + "".join(random.choices(string.digits, k=digits))


def fmt_date(dt: datetime | None) -> str | None:
    dt = as_utc(dt)
    return dt.strftime("%d %b %Y") if dt else None


def fmt_dt(dt: datetime | None) -> str | None:
    dt = as_utc(dt)
    return dt.strftime("%d %b %Y, %I:%M %p UTC") if dt else None


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    return "*" * max(len(phone) - 4, 0) + phone[-4:]


def mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return email
    name, domain = email.split("@", 1)
    return (name[:2] + "***" if len(name) > 2 else name[0] + "***") + "@" + domain
