"""Things Genie decides in code, never in the model."""
import re

from app.services.guardrails import ALIASES, NAME_HINTS, TAGGED

_GO = r"(?:confirm|confirmed|go ahead|place it|place the order|place order|order it|kar do)"
_YES = re.compile(
    rf"(?:yes|yep|yeah|haan)(?:[ ,]+(?:please|{_GO}))*"
    rf"|(?:(?:ok|okay|sure|please)[ ,]+)?{_GO}(?:[ ,]+please)?"
)
_TERMS = sorted(TAGGED | set(ALIASES) | set(NAME_HINTS) | {"shell fish"}, key=len, reverse=True)
_TERM = "|".join(t.replace("_", " ") for t in _TERMS)
_LIST = rf"(?:{_TERM})(?:\s*(?:,|and|or|&)\s*(?:{_TERM}))*"
_ALLERGY = re.compile(rf"(?:allergic to|allergy to|no|without|avoid)\s+({_LIST})\b|\b({_TERM})[- ](?:free|allergy)")
_LIMIT = re.compile(
    r"(?:under|below|within|less than|max(?:imum)?(?: of)?|upto|up to)\s*(?:₹|rs\.?|inr)?\s*(\d{2,6})"
    r"(?!\d|\s*(?:min|hour|km))"
)


def is_yes(text: str) -> bool:
    """Only an unconditional yes counts: 'yes but make it two' does not."""
    cleaned = text.strip().lower().rstrip(".! ")
    return bool(cleaned) and bool(_YES.fullmatch(cleaned))


def stated_allergens(text: str) -> list[str]:
    found: list[str] = []
    for a, b in _ALLERGY.findall(text.lower()):
        found += re.findall(_TERM, a or b)
    return sorted(set(found))


def stated_diet(text: str) -> str | None:
    t = text.lower()
    if re.search(r"\bjain\b", t):
        return "jain"
    if re.search(r"\b(i am|i'm|im) (a )?(pure )?veg(etarian)?\b|(?<!non[- ])\bveg(etarian)?\b (food|dinner|lunch|meal)", t):
        return "veg"
    return None


def stated_limit(text: str) -> int | None:
    match = _LIMIT.search(text.lower())
    return int(match.group(1)) if match else None
