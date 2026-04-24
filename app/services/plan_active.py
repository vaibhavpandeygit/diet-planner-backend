"""Whether the user has a meal plan whose 7 day window still includes "today" (user TZ)."""

from datetime import date, datetime, timedelta

from app.services.timezone_util import get_zoneinfo

PLAN_LENGTH_DAYS = 7


def _today_in_tz(tz_name: str) -> date:
    return datetime.now(get_zoneinfo(tz_name or "UTC")).date()


def user_has_active_plan(db, user_id: str, tz_name: str) -> bool:
    today = _today_in_tz(tz_name)
    all_plans = list(
        db.weekly_plans.find({"user_id": user_id}).sort("week_start", -1)
    )
    for p in all_plans:
        try:
            start = date.fromisoformat(p["week_start"][:10])
        except (TypeError, ValueError):
            continue
        if start <= today <= start + timedelta(days=PLAN_LENGTH_DAYS - 1):
            return True
    return False
