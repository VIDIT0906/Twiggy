from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.asynchronous.database import AsyncDatabase

from app.core.db import get_db
from app.core.errors import DomainError
from app.core.security import user_for_token

bearer = HTTPBearer(auto_error=False)
DB = Annotated[AsyncDatabase, Depends(get_db)]


async def current_user(db: DB, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> dict:
    user = await user_for_token(db, creds.credentials) if creds else None
    if not user:
        raise DomainError("UNAUTHORIZED", "Missing or invalid bearer token.", 401)
    return user


User = Annotated[dict, Depends(current_user)]
