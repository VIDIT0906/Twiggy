import json
import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.agent.genie import run_turn
from app.api.deps import DB, User, bearer
from app.core.errors import DomainError

router = APIRouter(prefix="/api", tags=["genie"])
log = logging.getLogger("genie")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@router.post("/chat")
async def chat(body: ChatRequest, request: Request, user: User, db: DB,
               creds: HTTPAuthorizationCredentials = Depends(bearer)):
    async def stream():
        try:
            async for event in run_turn(db, request.app.state.mcp_app, user, creds.credentials, body.message):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as exc:
            log.exception("chat turn failed")
            message = exc.message if isinstance(exc, DomainError) else "Genie hit a problem. Please try again."
            yield f"data: {json.dumps({'type': 'error', 'text': message})}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.delete("/chat", status_code=204)
async def reset(user: User, db: DB):
    await db.chats.delete_one({"_id": user["_id"]})
    await db.carts.delete_one({"_id": user["_id"]})
