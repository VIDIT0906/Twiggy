from pymongo import ASCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings

_client: AsyncMongoClient | None = None


def get_db() -> AsyncDatabase:
    global _client
    s = get_settings()
    if _client is None:
        _client = AsyncMongoClient(s.mongo_uri, tz_aware=True)
    return _client[s.mongo_db]


async def close_db() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


async def ensure_indexes(db: AsyncDatabase) -> None:
    await db.users.create_index("email", unique=True)
    await db.tokens.create_index("expires_at", expireAfterSeconds=0)
    await db.dishes.create_index("restaurant_id")
    await db.restaurants.create_index("city")
    await db.orders.create_index([("user_id", ASCENDING), ("placed_at", ASCENDING)])
    await db.confirmations.create_index("expires_at", expireAfterSeconds=3600)
