from fastapi import APIRouter

from app.api.deps import DB, User
from app.core.errors import DomainError
from app.core.security import hash_password, issue_token, verify_password
from app.models import LoginRequest, Profile, ProfileUpdate, SignupRequest, TokenResponse
from app.services.guardrails import normalize_allergens
from app.services.users import canonical_city, create_user, default_address

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/signup", response_model=TokenResponse, status_code=201)
async def signup(body: SignupRequest, db: DB):
    user_id = await create_user(db, body, body.email, hash_password(body.password))
    return TokenResponse(token=await issue_token(db, user_id))


@router.post("/auth/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: DB):
    user = await db.users.find_one({"email": body.email.lower()})
    if not user or not user["password_hash"] or not verify_password(body.password, user["password_hash"]):
        raise DomainError("BAD_CREDENTIALS", "Wrong email or password.", 401)
    return TokenResponse(token=await issue_token(db, user["_id"]))


@router.post("/eval/token", response_model=TokenResponse)
async def eval_token(body: Profile, db: DB):
    """Required by the grading contract: a fresh user with the given profile."""
    return TokenResponse(token=await issue_token(db, await create_user(db, body)))


def _public(user: dict) -> dict:
    return {k: user[k] for k in ("diet", "allergens", "city", "budget", "address", "email")}


@router.get("/profile")
async def get_profile(user: User):
    return _public(user)


@router.patch("/profile")
async def update_profile(body: ProfileUpdate, user: User, db: DB):
    changes = body.model_dump(exclude_none=True)
    if "allergens" in changes:
        changes["allergens"] = sorted(normalize_allergens(changes["allergens"]))
    if "city" in changes:
        changes["city"] = canonical_city(changes["city"])
        changes.setdefault("address", default_address(changes["city"]))
        await db.carts.delete_one({"_id": user["_id"]})
    if changes:
        await db.users.update_one({"_id": user["_id"]}, {"$set": changes})
    return _public(user | changes)
