from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import DomainError
from app.models import DishBrief, DishOut, MenuOut, RestaurantOut
from app.services.geo import eta_minutes, is_open
from app.services.guardrails import Constraints


def _dish_out(dish: dict, restaurant: dict, user: dict) -> DishOut:
    eta = eta_minutes(restaurant, user["address"], dish["prep_minutes"])
    return DishOut(id=dish["_id"], eta_minutes=eta, **{k: v for k, v in dish.items() if k != "_id"})


def _matches(d: DishOut, veg: bool | None, max_price: int | None, max_eta: int | None,
             min_spice: int | None, max_spice: int | None, query: str | None) -> bool:
    return (
        (not veg or d.veg_type == "veg")
        and (max_price is None or d.price <= max_price)
        and (max_eta is None or d.eta_minutes <= max_eta)
        and (min_spice is None or d.spice_level >= min_spice)
        and (max_spice is None or d.spice_level <= max_spice)
        and (not query or all(w in d.name.lower() for w in query.lower().split()))
    )


async def search_restaurants(
    db: AsyncDatabase, user: dict, constraints: Constraints, *, cuisine: str | None = None,
    veg: bool | None = None, max_price: int | None = None, min_rating: float | None = None,
    max_eta: int | None = None, min_spice: int | None = None, query: str | None = None,
    open_only: bool = True, limit: int = 10, name: str | None = None,
) -> list[RestaurantOut]:
    """Only restaurants in the user's city that have at least one safe, matching dish."""
    flt: dict = {"city": user["city"]}
    if min_rating is not None:
        flt["rating"] = {"$gte": min_rating}
    restaurants = {r["_id"]: r async for r in db.restaurants.find(flt, {"description": 0})}
    if cuisine:
        restaurants = {k: r for k, r in restaurants.items() if r["cuisine"].lower() == cuisine.strip().lower()}
    if name:
        restaurants = {k: r for k, r in restaurants.items() if name.strip().lower() in r["name"].lower()}
    if open_only:
        restaurants = {k: r for k, r in restaurants.items() if is_open(r)}

    hits: dict[str, list[DishOut]] = {}
    async for dish in db.dishes.find({"restaurant_id": {"$in": list(restaurants)}}):
        if not constraints.allows(dish):
            continue
        out = _dish_out(dish, restaurants[dish["restaurant_id"]], user)
        if _matches(out, veg, max_price, max_eta, min_spice, None, query):
            hits.setdefault(dish["restaurant_id"], []).append(out)

    results = [
        RestaurantOut(
            id=rid, **{k: restaurants[rid][k] for k in ("name", "city", "cuisine", "rating", "price_band")},
            open_now=is_open(restaurants[rid]), eta_minutes=min(d.eta_minutes for d in dishes),
            matching_dishes=len(dishes),
            top_dishes=[DishBrief(**d.model_dump(include=set(DishBrief.model_fields)))
                        for d in sorted(dishes, key=lambda d: (-d.rating, d.price, d.id))[:3]],
        )
        for rid, dishes in hits.items()
    ]
    results.sort(key=lambda r: (-r.rating, r.eta_minutes, r.id))
    return results[:limit]


async def get_menu(
    db: AsyncDatabase, user: dict, constraints: Constraints, restaurant_id: str, *,
    veg: bool | None = None, max_price: int | None = None, max_eta: int | None = None,
    min_spice: int | None = None, max_spice: int | None = None, query: str | None = None,
) -> MenuOut:
    restaurant = await db.restaurants.find_one({"_id": restaurant_id}, {"description": 0})
    if not restaurant:
        raise DomainError("NOT_FOUND", f"No restaurant with id {restaurant_id}.", 404)
    dishes, hidden = [], 0
    async for dish in db.dishes.find({"restaurant_id": restaurant_id}).sort("_id"):
        if not constraints.allows(dish):
            hidden += 1
            continue
        out = _dish_out(dish, restaurant, user)
        if _matches(out, veg, max_price, max_eta, min_spice, max_spice, query):
            dishes.append(out)
    return MenuOut(restaurant_id=restaurant_id, restaurant_name=restaurant["name"],
                   open_now=is_open(restaurant), dishes=dishes, hidden_for_safety=hidden)
