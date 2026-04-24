from datetime import date, datetime, timedelta

from app.services.timezone_util import get_zoneinfo


def compute_streak_from_checkins(checkins_by_date: dict[str, str], tz_name: str) -> int:
    """
    checkins_by_date: ISO date string 'YYYY-MM-DD' -> status ('completed'|'partial'|'skipped')
    Streak: consecutive calendar days ending at the latest day that counts, where only
    'completed' continues the chain. If today is not completed, we still count backwards
    from yesterday so the user sees yesterday's streak until they fail today.
    """
    tz = get_zoneinfo(tz_name)
    today = datetime.now(tz).date()

    def status_for_day(d: date) -> str | None:
        key = d.isoformat()
        return checkins_by_date.get(key)

    streak = 0
    d = today
    # If today not completed, start counting from yesterday
    today_s = status_for_day(today)
    if today_s != "completed":
        d = today - timedelta(days=1)

    while True:
        s = status_for_day(d)
        if s == "completed":
            streak += 1
            d -= timedelta(days=1)
        else:
            break
    return streak
