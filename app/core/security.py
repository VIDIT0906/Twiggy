import hashlib
import secrets
from datetime import timedelta

from pwdlib import PasswordHash
from pymongo.asynchronous.database import AsyncDatabase

from app.core.clock import utcnow
from app.core.config import get_settings

_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return _hasher.verify(password, hashed)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def issue_token(db: AsyncDatabase, user_id: str) -> str:
    token = "tw_" + secrets.token_urlsafe(32)
    expires = utcnow() + timedelta(days=get_settings().token_ttl_days)
    await db.tokens.insert_one({"_id": _digest(token), "user_id": user_id, "expires_at": expires})
    return token


async def user_for_token(db: AsyncDatabase, token: str) -> dict | None:
    """Shared by the REST API and (stage 2) the MCP server."""
    row = await db.tokens.find_one({"_id": _digest(token), "expires_at": {"$gt": utcnow()}})
    return await db.users.find_one({"_id": row["user_id"]}) if row else None


async def revoke_token(db: AsyncDatabase, token: str) -> None:
    await db.tokens.delete_one({"_id": _digest(token)})
