from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from app.core.config import get_settings

IST = ZoneInfo("Asia/Kolkata")


def utcnow() -> datetime:
    """Real time: tokens, confirmations, order timelines."""
    return datetime.now(UTC)


def business_now() -> datetime:
    """IST time for opening hours; can be pinned for reproducible evals."""
    fixed = get_settings().business_clock
    return (datetime.fromisoformat(fixed) if fixed else utcnow()).astimezone(IST)
