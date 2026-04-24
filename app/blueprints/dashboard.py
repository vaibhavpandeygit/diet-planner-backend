from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, jsonify
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.db import get_db
from app.services.daily_quote_service import get_or_create_daily_quote
from app.services.streak import compute_streak_from_checkins
from app.services.timezone_util import now_local_date_iso

bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


def _today_iso(tz_name: str) -> str:
    return now_local_date_iso(tz_name)


@bp.get("/")
@jwt_required()
def dashboard():
    uid = get_jwt_identity()
    db = get_db()
    profile = db.profiles.find_one({"user_id": uid}) or {}
    tz = profile.get("timezone") or "UTC"
    goal = profile.get("goal") or "Wellness"

    today = _today_iso(tz)

    cur = db.daily_checkins.find(
        {"user_id": uid},
        {"date": 1, "status": 1, "reason_code": 1, "mood": 1},
    ).sort("date", -1).limit(120)

    by_date: dict[str, str] = {}
    recent: list[dict] = []
    for doc in cur:
        d = doc["date"]
        key = d if isinstance(d, str) else d.isoformat()[:10]
        by_date[key] = doc.get("status", "skipped")
        recent.append(
            {
                "date": key,
                "status": doc.get("status"),
                "reason_code": doc.get("reason_code"),
                "mood": doc.get("mood"),
            }
        )

    streak = compute_streak_from_checkins(by_date, tz)
    db.user_stats.update_one(
        {"user_id": uid},
        {"$set": {"current_streak": streak, "updated_at": datetime.now(timezone.utc)}},
    )

    today_doc = db.daily_checkins.find_one({"user_id": uid, "date": today})

    td = date.fromisoformat(today)
    all_plans = list(
        db.weekly_plans.find({"user_id": uid}).sort("week_start", -1)
    )
    active_plan = None
    for p in all_plans:
        try:
            s = date.fromisoformat(p["week_start"][:10])
        except (TypeError, ValueError):
            continue
        if s <= td <= s + timedelta(days=6):
            active_plan = p
            break
    if active_plan:
        try:
            plan_start = date.fromisoformat(active_plan["week_start"][:10])
        except (TypeError, ValueError):
            plan_start = td
        week_dates = [(plan_start + timedelta(days=i)).isoformat() for i in range(7)]
    else:
        monday = td - timedelta(days=td.weekday())
        week_dates = [(monday + timedelta(days=i)).isoformat() for i in range(7)]

    done = sum(1 for d in week_dates if by_date.get(d) == "completed")
    week_progress_pct = round(100 * done / 7)

    quote_payload = get_or_create_daily_quote(db, uid, today, goal, recent)

    return jsonify(
        {
            "today": today,
            "current_streak": streak,
            "week_progress_pct": week_progress_pct,
            "today_checkin": today_doc
            and {
                "date": today_doc.get("date"),
                "status": today_doc.get("status"),
                "reason_code": today_doc.get("reason_code"),
                "mood": today_doc.get("mood"),
            },
            "quote": quote_payload,
            "has_plan_this_week": bool(active_plan),
            "goal": goal,
        }
    )
