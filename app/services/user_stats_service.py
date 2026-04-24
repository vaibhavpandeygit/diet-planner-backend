from datetime import datetime, timezone

from app.db import get_db
from app.services.streak import compute_streak_from_checkins


def recompute_and_save_streak(user_id: str, timezone_name: str) -> int:
    db = get_db()
    cur = db.daily_checkins.find(
        {"user_id": user_id},
        {"date": 1, "status": 1},
    ).sort("date", -1).limit(400)

    by_date: dict[str, str] = {}
    for doc in cur:
        d = doc["date"]
        if hasattr(d, "isoformat"):
            key = d.isoformat()[:10]
        else:
            key = str(d)[:10]
        by_date[key] = doc.get("status", "skipped")

    streak = compute_streak_from_checkins(by_date, timezone_name or "UTC")
    now = datetime.now(timezone.utc)
    db.user_stats.update_one(
        {"user_id": user_id},
        {"$set": {"current_streak": streak, "updated_at": now}},
    )
    return streak
