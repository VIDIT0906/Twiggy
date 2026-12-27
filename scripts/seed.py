"""Idempotent seed: python -m scripts.seed"""
import asyncio
import json
from pathlib import Path

from pymongo import ReplaceOne

from app.core.db import close_db, ensure_indexes, get_db

DATA = Path(__file__).resolve().parent.parent / "data"


async def seed(db) -> dict[str, int]:
    await ensure_indexes(db)
    counts = {}
    for name in ("restaurants", "dishes"):
        rows = json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))
        docs = [{"_id": r.pop("id"), **r} for r in rows]
        ops = [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs]
        await db[name].bulk_write(ops, ordered=False)
        counts[name] = await db[name].count_documents({})
    return counts


async def main() -> None:
    print(await seed(get_db()))
    await close_db()


if __name__ == "__main__":
    asyncio.run(main())
