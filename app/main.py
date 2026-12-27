from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import auth, commerce
from app.core.db import close_db, ensure_indexes, get_db
from app.core.errors import DomainError


@asynccontextmanager
async def lifespan(app: FastAPI):
    await ensure_indexes(get_db())
    yield
    await close_db()


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(commerce.router)


@app.exception_handler(DomainError)
async def domain_error(_: Request, exc: DomainError):
    return JSONResponse(exc.to_dict(), status_code=exc.status)


@app.get("/health")
async def health():
    return {"ok": True}
