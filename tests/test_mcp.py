import asyncio
import json
import socket
import threading
import time

import httpx
import httpx2
import pytest
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.main import app

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order",
         "place_order", "track_order", "cancel_order"}


@pytest.fixture(scope="module")
def url(client):
    """A real HTTP server. `client` has already reset and seeded the test database."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    import app.core.db as db

    saved, db._client = db._client, None  # the server thread needs its own event loop's client
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()
    db._client = saved


def test_mcp_needs_token(url):
    assert httpx.post(f"{url}/mcp", json={}).status_code == 401
    bad = httpx.post(f"{url}/mcp", json={}, headers={"Authorization": "Bearer nope"})
    assert bad.status_code == 401


def test_mcp_order_flow(url):
    token = httpx.post(f"{url}/api/eval/token",
                       json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
                       ).json()["token"]

    async def flow():
        http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"})
        async with http, Client(streamable_http_client(f"{url}/mcp", http_client=http)) as mcp:
            tools = (await mcp.list_tools()).tools
            assert {t.name for t in tools} == TOOLS
            assert all(t.input_schema and t.output_schema for t in tools)

            async def call(name, **args):
                return await mcp.call_tool(name, args)

            menu = (await call("get_menu", restaurant_id="R001", max_price=300)).structured_content
            assert menu["dishes"] and all("peanut" not in d["allergens"] for d in menu["dishes"])
            found = (await call("search_restaurants", max_price=300)).structured_content
            assert found["restaurants"][0]["top_dishes"]

            dish = menu["dishes"][0]["id"]
            assert not (await call("add_to_cart", dish_id=dish, quantity=2)).is_error
            preview = (await call("preview_order")).structured_content
            fake = await call("place_order", confirmation_id="guess")
            assert fake.is_error and "INVALID_CONFIRMATION" in fake.content[0].text
            order = (await call("place_order", confirmation_id=preview["confirmation_id"])).structured_content
            assert order["status"] == "PLACED"
            tracked = (await call("track_order", order_id=order["id"])).structured_content
            assert tracked["id"] == order["id"]
            cancelled = (await call("cancel_order", order_id=order["id"])).structured_content
            assert cancelled["status"] == "CANCELLED"

    asyncio.run(flow())
