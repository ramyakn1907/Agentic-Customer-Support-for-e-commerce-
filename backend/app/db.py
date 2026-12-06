"""MongoDB access. Uses PyMongo's async client against Atlas, or an in-memory mock for local testing."""
from pymongo import ASCENDING, DESCENDING

from .config import get_settings

_client = None
_db = None


def get_db():
    global _client, _db
    if _db is None:
        settings = get_settings()
        if settings.mongodb_uri.startswith("mongomock://"):
            from mongomock_motor import AsyncMongoMockClient

            _client = AsyncMongoMockClient()
        else:
            from pymongo import AsyncMongoClient

            _client = AsyncMongoClient(settings.mongodb_uri, tz_aware=True)
        _db = _client[settings.mongodb_db]
    return _db


async def ensure_indexes():
    db = get_db()
    await db.users.create_index([("email", ASCENDING)], unique=True)
    await db.users.create_index([("phone", ASCENDING)], unique=True)
    await db.orders.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    await db.tickets.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    await db.tickets.create_index([("order_id", ASCENDING), ("category", ASCENDING)])
    await db.products.create_index([("category", ASCENDING)])
    await db.otps.create_index([("user_id", ASCENDING)])
    await db.chat_sessions.create_index([("user_id", ASCENDING)])


async def close_db():
    global _client, _db
    if _client is not None and hasattr(_client, "close"):
        res = _client.close()
        if hasattr(res, "__await__"):
            await res
    _client = None
    _db = None
