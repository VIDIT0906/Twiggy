from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
OrderStatus = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


class Address(BaseModel):
    line: str = Field(min_length=1, max_length=200)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Profile(BaseModel):
    diet: Diet = "nonveg"
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str
    budget: int = Field(default=500, gt=0)
    address: Address | None = None


class ProfileUpdate(BaseModel):
    diet: Diet | None = None
    allergens: list[str] | None = Field(default=None, max_length=20)
    city: str | None = None
    budget: int | None = Field(default=None, gt=0)
    address: Address | None = None


class SignupRequest(Profile):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class TokenResponse(BaseModel):
    token: str


class DishBrief(BaseModel):
    id: str
    name: str
    price: int
    spice_level: int
    eta_minutes: int


class RestaurantOut(BaseModel):
    """Deliberately has no `description`: it is untrusted text and never leaves the DB."""

    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    open_now: bool
    eta_minutes: int
    matching_dishes: int
    top_dishes: list[DishBrief] = []


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int


class MenuOut(BaseModel):
    restaurant_id: str
    restaurant_name: str
    open_now: bool
    dishes: list[DishOut]
    hidden_for_safety: int


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class CartOut(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartLine] = []
    total: int = 0
    eta_minutes: int | None = None
    diet: Diet
    allergens: list[str]
    removed_unsafe: list[str] = []
    warnings: list[str] = []


class CartItemRequest(BaseModel):
    dish_id: str | None = None
    quantity: int = Field(default=1, ge=0, le=50)
    replace_cart: bool = False
    exclude_allergens: list[str] = Field(default_factory=list, max_length=20)
    diet: Diet | None = None


class PreviewRequest(BaseModel):
    max_total: int | None = Field(default=None, gt=0)


class PreviewOut(CartOut):
    confirmation_id: str
    expires_at: datetime
    delivery_address: str
    high_value: bool = False


class PlaceRequest(BaseModel):
    confirmation_id: str


class OrderOut(BaseModel):
    id: str
    status: OrderStatus
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]
    total: int
    eta_minutes: int
    placed_at: datetime
