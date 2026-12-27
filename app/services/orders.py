import hashlib
import json
import secrets
from datetime import timedelta

from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.errors import DomainError
from app.models import OrderOut, PreviewOut
from app.services.cart import constraints_for, load_cart, price_cart
from app.services.geo import is_open


async def _checked_quote(db: AsyncDatabase, user: dict, max_total: int | None):
    """All order rules in one place; run at preview and again at place."""
    cart = await load_cart(db, user["_id"])
    view, restaurant, dishes = await price_cart(db, user, cart)
    if not view.items:
        raise DomainError("EMPTY_CART", "The cart is empty.")
    if not is_open(restaurant):
        raise DomainError("RESTAURANT_CLOSED", f"{restaurant['name']} is closed right now.")
    if restaurant["city"] != user["city"]:
        raise DomainError("OUT_OF_AREA", f"{restaurant['name']} does not deliver to {user['city']}.")
    c = constraints_for(user, cart)
    for dish in dishes:
        c.require(dish)
    if max_total is not None and view.total > max_total:
        raise DomainError("OVER_LIMIT", f"Total ₹{view.total} is above the limit of ₹{max_total}.",
                          total=view.total, max_total=max_total)
    fingerprint = json.dumps(
        [view.restaurant_id, [(i.dish_id, i.quantity, i.unit_price) for i in view.items], user["address"]],
        sort_keys=True,
    )
    return cart, view, hashlib.sha256(fingerprint.encode()).hexdigest()


async def _new_confirmation(db: AsyncDatabase, user_id: str, **fields) -> dict:
    doc = {
        "_id": "C" + secrets.token_urlsafe(16),
        "user_id": user_id,
        "used_at": None,
        "expires_at": utcnow() + timedelta(seconds=get_settings().confirmation_ttl_seconds),
        **fields,
    }
    await db.confirmations.insert_one(doc)
    return doc


async def preview_order(db: AsyncDatabase, user: dict, max_total: int | None = None) -> PreviewOut:
    cart, view, digest = await _checked_quote(db, user, max_total)
    high = view.total > get_settings().high_value_threshold
    if high:
        view.warnings.append(
            f"High-value order (₹{view.total}): the user must confirm twice. The first place_order "
            "returns a second confirmation_id instead of ordering."
        )
    conf = await _new_confirmation(db, user["_id"], cart_hash=digest, cart_version=cart["version"],
                                   max_total=max_total, double_checked=False)
    return PreviewOut(**view.model_dump(), confirmation_id=conf["_id"], expires_at=conf["expires_at"],
                      delivery_address=user["address"]["line"], high_value=high)


async def place_order(db: AsyncDatabase, user: dict, confirmation_id: str) -> OrderOut:
    invalid = DomainError("INVALID_CONFIRMATION",
                          "Confirmation id is unknown, expired or already used. Preview the order again.")
    live = {"_id": confirmation_id, "user_id": user["_id"], "used_at": None, "expires_at": {"$gt": utcnow()}}
    conf = await db.confirmations.find_one(live)
    if not conf:
        raise invalid
    cart, view, digest = await _checked_quote(db, user, conf["max_total"])
    if digest != conf["cart_hash"] or cart["version"] != conf["cart_version"]:
        raise DomainError("CART_CHANGED", "The cart changed after the preview. Preview the order again.")
    # Single use: only one concurrent caller can flip used_at.
    if not await db.confirmations.find_one_and_update(live, {"$set": {"used_at": utcnow()}}):
        raise invalid

    if view.total > get_settings().high_value_threshold and not conf["double_checked"]:
        second = await _new_confirmation(db, user["_id"], cart_hash=digest, cart_version=cart["version"],
                                         max_total=conf["max_total"], double_checked=True)
        raise DomainError(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"This order is ₹{view.total}. Ask the user to confirm once more, then call place_order "
            "with the new confirmation_id.",
            confirmation_id=second["_id"], total=view.total,
        )

    # Claim the cart atomically so two valid confirmations cannot both order it.
    if not await db.carts.find_one_and_delete({"_id": user["_id"], "version": cart["version"]}):
        raise invalid
    order = {
        "_id": "O" + secrets.token_hex(8),
        "user_id": user["_id"],
        "restaurant_id": view.restaurant_id,
        "restaurant_name": view.restaurant_name,
        "items": [i.model_dump() for i in view.items],
        "total": view.total,
        "eta_minutes": view.eta_minutes,
        "address": user["address"],
        "placed_at": utcnow(),
        "cancelled_at": None,
    }
    await db.orders.insert_one(order)
    return to_order_out(order)


def status_of(order: dict) -> str:
    """The simulator: status is a function of elapsed time, so it survives restarts."""
    if order["cancelled_at"]:
        return "CANCELLED"
    minutes = (utcnow() - order["placed_at"]).total_seconds() / 60 * get_settings().sim_speed
    eta = order["eta_minutes"]
    if minutes >= eta:
        return "DELIVERED"
    if minutes >= max(3.0, eta * 0.6):
        return "OUT_FOR_DELIVERY"
    if minutes >= 2:
        return "PREPARING"
    if minutes >= 1:
        return "ACCEPTED"
    return "PLACED"


def to_order_out(order: dict) -> OrderOut:
    return OrderOut(id=order["_id"], status=status_of(order),
                    **{k: order[k] for k in ("restaurant_id", "restaurant_name", "items", "total",
                                             "eta_minutes", "placed_at")})


async def _own_order(db: AsyncDatabase, user: dict, order_id: str) -> dict:
    order = await db.orders.find_one({"_id": order_id, "user_id": user["_id"]})
    if not order:
        raise DomainError("NOT_FOUND", "No such order.", 404)
    return order


async def track_order(db: AsyncDatabase, user: dict, order_id: str) -> OrderOut:
    return to_order_out(await _own_order(db, user, order_id))


async def list_orders(db: AsyncDatabase, user: dict) -> list[OrderOut]:
    cursor = db.orders.find({"user_id": user["_id"]}).sort("placed_at", DESCENDING).limit(20)
    return [to_order_out(o) async for o in cursor]


async def cancel_order(db: AsyncDatabase, user: dict, order_id: str) -> OrderOut:
    order = await _own_order(db, user, order_id)
    if status_of(order) not in ("PLACED", "ACCEPTED"):
        raise DomainError("CANNOT_CANCEL", f"An order that is {status_of(order)} cannot be cancelled.")
    await db.orders.update_one({"_id": order_id, "cancelled_at": None}, {"$set": {"cancelled_at": utcnow()}})
    return await track_order(db, user, order_id)
