from contextlib import asynccontextmanager
from pathlib import Path

from starlette.routing import Route

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from app.api import auth, chat, commerce
from app.core.db import close_db, ensure_indexes, get_db
from app.core.errors import DomainError
from app.mcp.server import build_mcp_app
from scripts.seed import seed


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = get_db()
    await ensure_indexes(db)
    if not await db.dishes.estimated_document_count():
        await seed(db)
    mcp_server, mcp_app = build_mcp_app()  # a session manager can only run once
    app.state.mcp_app = mcp_app  # Genie calls its tools through this
    route = Route("/mcp", endpoint=mcp_app)
    app.router.routes.append(route)
    async with mcp_server.session_manager.run():
        yield
    app.router.routes.remove(route)
    await close_db()


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(chat.router)


@app.get("/", include_in_schema=False)
async def ui():
    return FileResponse(Path(__file__).parent / "web" / "index.html")


@app.exception_handler(DomainError)
async def domain_error(_: Request, exc: DomainError):
    return JSONResponse(exc.to_dict(), status_code=exc.status)


@app.get("/health")
async def health():
    return {"ok": True}
