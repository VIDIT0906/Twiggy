from fastapi import APIRouter, Query

from app.api.deps import DB, User
from app.models import (CartItemRequest, CartOut, MenuOut, OrderOut, PlaceRequest, PreviewOut,
                        PreviewRequest, RestaurantOut)
from app.services import cart, catalogue, orders

router = APIRouter(prefix="/api", tags=["commerce"])


@router.get("/restaurants", response_model=list[RestaurantOut])
async def restaurants(
    user: User, db: DB, cuisine: str | None = None, veg: bool | None = None,
    max_price: int | None = None, min_rating: float | None = None, max_eta: int | None = None,
    min_spice: int | None = None, q: str | None = None, open_only: bool = True,
    limit: int = Query(10, ge=1, le=50),
):
    c = cart.constraints_for(user, await cart.load_cart(db, user["_id"]))
    return await catalogue.search_restaurants(
        db, user, c, cuisine=cuisine, veg=veg, max_price=max_price, min_rating=min_rating,
        max_eta=max_eta, min_spice=min_spice, query=q, open_only=open_only, limit=limit)


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
async def menu(
    restaurant_id: str, user: User, db: DB, veg: bool | None = None, max_price: int | None = None,
    max_eta: int | None = None, min_spice: int | None = None, max_spice: int | None = None,
    q: str | None = None,
):
    c = cart.constraints_for(user, await cart.load_cart(db, user["_id"]))
    return await catalogue.get_menu(db, user, c, restaurant_id, veg=veg, max_price=max_price,
                                    max_eta=max_eta, min_spice=min_spice, max_spice=max_spice, query=q)


@router.get("/cart", response_model=CartOut)
async def view_cart(user: User, db: DB):
    return await cart.view_cart(db, user)


@router.post("/cart/items", response_model=CartOut)
async def set_cart_item(body: CartItemRequest, user: User, db: DB):
    return await cart.update_cart(db, user, body)


@router.delete("/cart", status_code=204)
async def clear_cart(user: User, db: DB):
    await db.carts.delete_one({"_id": user["_id"]})


@router.post("/orders/preview", response_model=PreviewOut)
async def preview(body: PreviewRequest, user: User, db: DB):
    return await orders.preview_order(db, user, body.max_total)


@router.post("/orders", response_model=OrderOut, status_code=201)
async def place(body: PlaceRequest, user: User, db: DB):
    return await orders.place_order(db, user, body.confirmation_id)


@router.get("/orders", response_model=list[OrderOut])
async def history(user: User, db: DB):
    return await orders.list_orders(db, user)


@router.get("/orders/{order_id}", response_model=OrderOut)
async def track(order_id: str, user: User, db: DB):
    return await orders.track_order(db, user, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
async def cancel(order_id: str, user: User, db: DB):
    return await orders.cancel_order(db, user, order_id)
