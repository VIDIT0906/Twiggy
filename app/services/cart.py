from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import DomainError
from app.models import CartItemRequest, CartLine, CartOut
from app.services.geo import eta_minutes, is_open
from app.services.guardrails import Constraints, normalize_allergens


async def load_cart(db: AsyncDatabase, user_id: str) -> dict:
    return await db.carts.find_one({"_id": user_id}) or {
        "_id": user_id, "restaurant_id": None, "items": {}, "allergens": [], "diet": None, "version": 0,
    }


def constraints_for(user: dict, cart: dict) -> Constraints:
    return Constraints.build(user["diet"], user["allergens"], cart.get("diet"), cart.get("allergens"))


async def price_cart(db: AsyncDatabase, user: dict, cart: dict) -> tuple[CartOut, dict | None, list[dict]]:
    """Price from the live catalogue; returns (view, restaurant, dish documents)."""
    c = constraints_for(user, cart)
    view = CartOut(diet=c.strictest_diet, allergens=sorted(c.allergens))
    if not cart["items"]:
        return view, None, []
    restaurant = await db.restaurants.find_one({"_id": cart["restaurant_id"]}, {"description": 0})
    dishes = await db.dishes.find({"_id": {"$in": list(cart["items"])}}).sort("_id").to_list()
    view.restaurant_id, view.restaurant_name = restaurant["_id"], restaurant["name"]
    view.items = [
        CartLine(dish_id=d["_id"], name=d["name"], quantity=cart["items"][d["_id"]],
                 unit_price=d["price"], line_total=d["price"] * cart["items"][d["_id"]])
        for d in dishes
    ]
    view.total = sum(line.line_total for line in view.items)
    view.eta_minutes = eta_minutes(restaurant, user["address"], max(d["prep_minutes"] for d in dishes))
    if view.total > user["budget"]:
        view.warnings.append(f"Total ₹{view.total} is above your usual budget of ₹{user['budget']}.")
    return view, restaurant, dishes


async def view_cart(db: AsyncDatabase, user: dict) -> CartOut:
    view, _, _ = await price_cart(db, user, await load_cart(db, user["_id"]))
    return view


async def update_cart(db: AsyncDatabase, user: dict, req: CartItemRequest) -> CartOut:
    """Set a dish's quantity (0 removes) and/or add session constraints."""
    cart = await load_cart(db, user["_id"])
    cart["allergens"] = sorted(set(cart["allergens"]) | normalize_allergens(req.exclude_allergens))
    if req.diet:
        order = ("nonveg", "eggetarian", "veg", "jain")
        cart["diet"] = max(cart["diet"] or "nonveg", req.diet, key=order.index)
    c = constraints_for(user, cart)

    # Newly stated constraints may make earlier items unsafe: drop and report them.
    removed = []
    async for dish in db.dishes.find({"_id": {"$in": list(cart["items"])}}):
        if not c.allows(dish):
            cart["items"].pop(dish["_id"])
            removed.append(dish["name"])

    refusal: DomainError | None = None
    if req.dish_id:
        try:
            await _set_quantity(db, user, cart, c, req)
        except DomainError as exc:
            refusal = exc  # still persist the constraints before reporting

    if not cart["items"]:
        cart["restaurant_id"] = None
    cart["version"] += 1
    await db.carts.replace_one({"_id": user["_id"]}, cart, upsert=True)
    if refusal:
        if removed:
            refusal.details["removed_unsafe"] = removed
        raise refusal
    view, _, _ = await price_cart(db, user, cart)
    view.removed_unsafe = removed
    return view


async def _set_quantity(db: AsyncDatabase, user: dict, cart: dict, c: Constraints, req: CartItemRequest) -> None:
    if req.quantity == 0:
        cart["items"].pop(req.dish_id, None)
        return
    dish = await db.dishes.find_one({"_id": req.dish_id})
    if not dish:
        raise DomainError("NOT_FOUND", f"No dish with id {req.dish_id}.", 404)
    restaurant = await db.restaurants.find_one({"_id": dish["restaurant_id"]}, {"description": 0})
    if restaurant["city"] != user["city"]:
        raise DomainError("OUT_OF_AREA", f"{restaurant['name']} does not deliver to {user['city']}.")
    if not is_open(restaurant):
        raise DomainError("RESTAURANT_CLOSED", f"{restaurant['name']} is closed right now.")
    c.require(dish)
    if cart["items"] and cart["restaurant_id"] != restaurant["_id"]:
        if not req.replace_cart:
            raise DomainError("DIFFERENT_RESTAURANT",
                              "The cart holds another restaurant's dishes. Set replace_cart to start over.")
        cart["items"] = {}
    cart["restaurant_id"] = restaurant["_id"]
    cart["items"][req.dish_id] = req.quantity
