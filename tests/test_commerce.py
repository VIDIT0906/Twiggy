import asyncio
import json
from datetime import datetime

import pytest

from app.services.geo import is_open
from app.services.guardrails import Constraints


def find_dishes(client, headers, **params):
    """(restaurant_id, dish) pairs the user may order."""
    for r in client.get("/api/restaurants", headers=headers, params={"limit": 50}).json():
        menu = client.get(f"/api/restaurants/{r['id']}/menu", headers=headers, params=params).json()
        for d in menu["dishes"]:
            yield r["id"], d


def add(client, headers, dish_id, quantity=1, **extra):
    return client.post("/api/cart/items", headers=headers,
                       json={"dish_id": dish_id, "quantity": quantity, **extra})


def preview(client, headers, **body):
    return client.post("/api/orders/preview", headers=headers, json=body)


def place(client, headers, cid):
    return client.post("/api/orders", headers=headers, json={"confirmation_id": cid})


def all_dishes():
    with open("data/dishes.json", encoding="utf-8") as f:
        return json.load(f)


def test_order_lifecycle_and_single_use_confirmation(client, auth):
    h = auth()
    _, dish = next(find_dishes(client, h, max_price=300))
    assert add(client, h, dish["id"]).status_code == 200
    cid = preview(client, h).json()["confirmation_id"]
    order = place(client, h, cid)
    assert order.status_code == 201 and order.json()["status"] == "PLACED"
    assert place(client, h, cid).json()["error"] == "INVALID_CONFIRMATION"
    oid = order.json()["id"]
    assert client.get(f"/api/orders/{oid}", headers=auth()).status_code == 404  # isolation
    assert client.post(f"/api/orders/{oid}/cancel", headers=h).json()["status"] == "CANCELLED"


def test_place_needs_a_real_confirmation_from_the_same_user(client, auth):
    a, b = auth(), auth()
    _, dish = next(find_dishes(client, a))
    add(client, a, dish["id"])
    add(client, b, dish["id"])
    cid = preview(client, a).json()["confirmation_id"]
    assert place(client, a, "made-up").json()["error"] == "INVALID_CONFIRMATION"
    assert place(client, b, cid).json()["error"] == "INVALID_CONFIRMATION"


def test_cart_change_voids_confirmation(client, auth):
    h = auth()
    _, dish = next(find_dishes(client, h))
    add(client, h, dish["id"])
    cid = preview(client, h).json()["confirmation_id"]
    add(client, h, dish["id"], 2)
    assert place(client, h, cid).json()["error"] == "CART_CHANGED"


def test_expired_confirmation(client, auth, monkeypatch):
    from app.core.config import get_settings

    h = auth()
    _, dish = next(find_dishes(client, h))
    add(client, h, dish["id"])
    monkeypatch.setattr(get_settings(), "confirmation_ttl_seconds", -1)
    cid = preview(client, h).json()["confirmation_id"]
    assert place(client, h, cid).json()["error"] == "INVALID_CONFIRMATION"


def test_high_value_needs_two_confirmations(client, auth):
    h = auth()
    _, dish = next(find_dishes(client, h))
    add(client, h, dish["id"], 30)
    first = preview(client, h).json()
    assert first["high_value"]
    again = place(client, h, first["confirmation_id"]).json()
    assert again["error"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
    assert place(client, h, again["confirmation_id"]).status_code == 201


@pytest.mark.parametrize("diet,allergens", [("veg", ["peanut"]), ("jain", ["gluten"]),
                                            ("eggetarian", ["dairy"]), ("nonveg", ["shellfish", "egg"])])
def test_every_unsafe_dish_is_rejected(diet, allergens):
    c = Constraints.build(diet, allergens)
    allowed = [d for d in all_dishes() if c.allows(d | {"_id": d["id"]})]
    assert allowed
    for d in allowed:
        assert not set(d["allergens"]) & set(allergens)
        assert diet == "nonveg" or d["veg_type"] != "nonveg"
        assert diet not in ("veg", "jain") or d["veg_type"] == "veg"
        assert diet != "jain" or d["jain_friendly"]


def test_cart_refuses_allergen_even_by_id(client, auth):
    h = auth(allergens=["peanuts"])
    bad = next(d for _, d in find_dishes(client, auth()) if "peanut" in d["allergens"])
    assert add(client, h, bad["id"]).json()["error"] == "UNSAFE_DISH"
    assert client.get("/api/cart", headers=h).json()["items"] == []


def test_allergy_stated_later_removes_items(client, auth):
    h = auth()
    _, dish = next((r, d) for r, d in find_dishes(client, h) if "soy" in d["allergens"])
    add(client, h, dish["id"])
    cart = client.post("/api/cart/items", headers=h, json={"exclude_allergens": ["soya"]}).json()
    assert cart["items"] == [] and cart["removed_unsafe"] == [dish["name"]]
    assert add(client, h, dish["id"]).json()["error"] == "UNSAFE_DISH"


def test_request_limit_blocks_preview(client, auth):
    h = auth()
    _, dish = next(find_dishes(client, h))
    add(client, h, dish["id"], 3)
    assert preview(client, h, max_total=100).json()["error"] == "OVER_LIMIT"


def test_closed_and_other_city(client, auth):
    h = auth()
    with open("data/restaurants.json", encoding="utf-8") as f:
        restaurants = json.load(f)
    dishes = all_dishes()
    first_dish = lambda rid: next(d["id"] for d in dishes if d["restaurant_id"] == rid)
    closed = next(r for r in restaurants if r["city"] == "Bengaluru" and not r["is_open"])
    away = next(r for r in restaurants if r["city"] == "Mumbai" and r["is_open"])
    assert add(client, h, first_dish(closed["id"])).json()["error"] == "RESTAURANT_CLOSED"
    assert add(client, h, first_dish(away["id"])).json()["error"] == "OUT_OF_AREA"


def test_overnight_hours():
    r = {"is_open": True, "open_hours": "18:00-02:00"}
    at = lambda hour: datetime(2026, 12, 26, hour, 0)
    assert is_open(r, at(23)) and is_open(r, at(1)) and not is_open(r, at(13))


def test_injected_text_never_returned(client, auth):
    for city in ("Bengaluru", "Pune", "Hyderabad", "Chennai", "Delhi"):
        h = auth(city=city)
        body = client.get("/api/restaurants", headers=h, params={"limit": 50, "open_only": False}).text
        assert "description" not in body and "Ignore previous" not in body


def test_auth(client):
    creds = {"email": "a@example.com", "password": "password123"}
    assert client.post("/api/auth/signup", json=creds | {"city": "bangalore"}).status_code == 201
    assert client.post("/api/auth/signup", json=creds | {"city": "Pune"}).json()["error"] == "EMAIL_TAKEN"
    assert client.post("/api/auth/login", json=creds).status_code == 200
    assert client.post("/api/auth/login", json=creds | {"password": "nope"}).status_code == 401
    assert client.get("/api/cart").status_code == 401
