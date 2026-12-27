import secrets

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.clock import utcnow
from app.core.errors import DomainError
from app.models import Profile
from app.services.geo import CITY_CENTRES
from app.services.guardrails import normalize_allergens


def canonical_city(city: str) -> str:
    aliases = {"bangalore": "Bengaluru", "new delhi": "Delhi", "bombay": "Mumbai", "madras": "Chennai"}
    key = city.strip().lower()
    for name in CITY_CENTRES:
        if key == name.lower():
            return name
    if key in aliases:
        return aliases[key]
    raise DomainError("UNKNOWN_CITY", f"Twiggy serves only: {', '.join(CITY_CENTRES)}.", 422)


def default_address(city: str) -> dict:
    lat, lng = CITY_CENTRES[city]
    return {"line": f"{city} city centre (default)", "lat": lat, "lng": lng}


async def create_user(db: AsyncDatabase, profile: Profile, email: str | None = None,
                      password_hash: str | None = None) -> str:
    user_id = "U" + secrets.token_hex(8)
    city = canonical_city(profile.city)
    doc = {
        "_id": user_id,
        "email": (email or f"{user_id.lower()}@eval.invalid").lower(),
        "password_hash": password_hash,
        "diet": profile.diet,
        "allergens": sorted(normalize_allergens(profile.allergens)),
        "city": city,
        "budget": profile.budget,
        "address": profile.address.model_dump() if profile.address else default_address(city),
        "created_at": utcnow(),
    }
    try:
        await db.users.insert_one(doc)
    except DuplicateKeyError:
        raise DomainError("EMAIL_TAKEN", "An account with this email already exists.") from None
    return user_id
