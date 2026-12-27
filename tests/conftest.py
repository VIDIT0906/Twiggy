import asyncio
import os

import pytest

os.environ.setdefault("MONGO_URI", "mongodb://localhost:27017")
os.environ["MONGO_DB"] = "twiggy_test"
os.environ["BUSINESS_CLOCK"] = "2026-12-26T13:00:00+05:30"

from fastapi.testclient import TestClient  # noqa: E402

from app.core.db import close_db, get_db  # noqa: E402
from app.main import app  # noqa: E402
from scripts.seed import seed  # noqa: E402


@pytest.fixture(scope="session")
def client():
    async def prepare():
        await get_db().client.drop_database("twiggy_test")
        await seed(get_db())
        await close_db()

    asyncio.run(prepare())
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth(client):
    def make(diet="nonveg", allergens=(), city="Bengaluru", budget=500):
        body = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
        token = client.post("/api/eval/token", json=body).json()["token"]
        return {"Authorization": f"Bearer {token}"}

    return make
