import asyncio

import httpx

from app.core.config import get_settings


async def complete(messages: list[dict], tools: list[dict]) -> tuple[dict, dict]:
    """One chat-completions call. Returns (assistant message, usage)."""
    s = get_settings()
    body = {"model": s.llm_model, "messages": messages, "tools": tools}
    async with httpx.AsyncClient(timeout=60) as http:
        for wait in (3, 10, 25, None):
            res = await http.post(f"{s.llm_base_url.rstrip('/')}/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {s.llm_api_key}"})
            if res.status_code not in (429, 500, 502, 503) or wait is None:
                break
            await asyncio.sleep(wait)
    if res.is_error:
        raise RuntimeError(f"LLM request failed ({res.status_code}): {res.text[:300]}")
    data = res.json()
    # Returned verbatim: Gemini needs its thought signatures echoed back with tool calls.
    return data["choices"][0]["message"], data.get("usage") or {}
