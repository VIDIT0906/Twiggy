import math
from datetime import datetime, time

from app.core.clock import business_now
from app.core.config import get_settings

CITY_CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def eta_minutes(restaurant: dict, address: dict, prep_minutes: int) -> int:
    km = haversine_km(restaurant["lat"], restaurant["lng"], address["lat"], address["lng"])
    return prep_minutes + math.ceil(km / get_settings().travel_speed_kmph * 60)


def is_open(restaurant: dict, now: datetime | None = None) -> bool:
    if not restaurant["is_open"]:
        return False
    if not get_settings().enforce_open_hours:
        return True
    opens, closes = (time.fromisoformat(x) for x in restaurant["open_hours"].split("-"))
    t = (now or business_now()).time()
    if opens <= closes:
        return opens <= t < closes
    return t >= opens or t < closes  # overnight, e.g. 18:00-02:00
