from datetime import datetime, timedelta, timezone

from app.models import User

PREMIUM_DAYS = 30


def utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def premium_is_active(user: User) -> bool:
    return user.is_premium and (
        user.premium_until is None or user.premium_until > utc_now_naive()
    )


def activate_premium(user: User) -> None:
    now = utc_now_naive()
    starts_at = (
        user.premium_until
        if premium_is_active(user) and user.premium_until is not None
        else now
    )
    user.premium_until = starts_at + timedelta(days=PREMIUM_DAYS)
    user.is_premium = True
