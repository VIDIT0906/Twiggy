"""Genie with a scripted model: checks everything the code decides, not the model's judgement."""
import json

import pytest

from app.agent import llm, rules


def test_rules():
    assert all(map(rules.is_yes, ["yes", "Yes!", "yes please", "ok place it", "confirm", "go ahead"]))
    assert not any(map(rules.is_yes, ["ok", "please", "yes but make it two", "no", "yesterday", "yes, change address"]))
    assert rules.stated_limit("spicy under ₹300 in 30 minutes") == 300
    assert rules.stated_limit("arrives within 30 minutes") is None
    assert rules.stated_allergens("no peanuts, I am allergic to soy and dairy") == ["dairy", "peanuts", "soy"]
    assert rules.stated_diet("I am vegetarian") == "veg"
    assert rules.stated_diet("non-veg dinner") is None


def script(monkeypatch, *steps):
    queue = list(steps)

    async def fake(messages, tools):
        assert "place_order" not in [t["function"]["name"] for t in tools]
        step = queue.pop(0)
        if isinstance(step, str):
            return {"role": "assistant", "content": step}, {}
        name, args = step
        return {"role": "assistant", "content": None, "tool_calls": [{
            "id": f"c{len(queue)}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}]}, {"prompt_tokens": 10}

    monkeypatch.setattr(llm, "complete", fake)


def say(client, headers, text):
    res = client.post("/api/chat", headers=headers, json={"message": text})
    events = [json.loads(x[6:]) for x in res.text.split("\n\n") if x]
    assert not [e for e in events if e["type"] == "error"], events
    return next(e["text"] for e in events if e["type"] == "reply"), events


def orders(client, headers):
    return client.get("/api/orders", headers=headers).json()


def safe_dish(client, headers):
    menu = client.get("/api/restaurants/R001/menu", headers=headers).json()
    return min(menu["dishes"], key=lambda d: d["price"])["id"]


@pytest.mark.parametrize("quantity,yeses", [(1, 1), (30, 2)])
def test_orders_only_after_yes(client, auth, monkeypatch, quantity, yeses):
    h = auth()
    # The model adds but "forgets" to preview: the code previews anyway.
    script(monkeypatch, ("add_to_cart", {"dish_id": safe_dish(client, h), "quantity": quantity}), "Added.")
    reply, _ = say(client, h, "get me that")
    assert 'Reply "yes"' in reply and not orders(client, h)
    for _ in range(yeses):
        assert not orders(client, h)
        say(client, h, "yes")
    assert len(orders(client, h)) == 1


def test_anything_but_yes_drops_the_pending_order(client, auth, monkeypatch):
    h = auth()
    script(monkeypatch, ("add_to_cart", {"dish_id": safe_dish(client, h)}), "Added.", "Sure, what instead?", "?")
    say(client, h, "get me that")
    say(client, h, "hmm not sure")
    say(client, h, "yes")
    assert not orders(client, h)
