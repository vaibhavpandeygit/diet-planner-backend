from datetime import datetime, timezone

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.db import get_db
from app.services.user_stats_service import recompute_and_save_streak

bp = Blueprint("checkins", __name__, url_prefix="/checkins")

ALLOWED_STATUS = {"completed", "partial", "skipped"}
ALLOWED_REASONS = {
    "time",
    "cravings",
    "budget",
    "social",
    "unwell",
    "forgot",
    "other",
    "",
}


@bp.post("/")
@jwt_required()
def create_or_update_checkin():
    uid = get_jwt_identity()
    data = request.get_json(silent=True) or {}
    date_str = data.get("date")
    status = data.get("status")
    reason_code = (data.get("reason_code") or "").strip() or ""
    note = (data.get("note") or "").strip()[:500]
    mood = data.get("mood")

    if not date_str or len(str(date_str)) < 10:
        return jsonify({"error": "Invalid date. Use YYYY-MM-DD."}), 400
    date_key = str(date_str)[:10]

    if status not in ALLOWED_STATUS:
        return jsonify({"error": "Invalid status."}), 400
    if reason_code not in ALLOWED_REASONS:
        return jsonify({"error": "Invalid reason_code."}), 400
    if mood is not None:
        try:
            mood = int(mood)
            if mood < 1 or mood > 5:
                raise ValueError()
        except (TypeError, ValueError):
            return jsonify({"error": "mood must be 1-5 or omitted."}), 400

    db = get_db()
    profile = db.profiles.find_one({"user_id": uid}) or {}
    tz = profile.get("timezone") or "UTC"

    now = datetime.now(timezone.utc)
    doc = {
        "user_id": uid,
        "date": date_key,
        "status": status,
        "reason_code": reason_code if status != "completed" else "",
        "note": note if status != "completed" else "",
        "mood": mood,
        "updated_at": now,
    }
    db.daily_checkins.update_one(
        {"user_id": uid, "date": date_key},
        {"$set": doc, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )

    streak = recompute_and_save_streak(uid, tz)
    return jsonify({"ok": True, "date": date_key, "status": status, "current_streak": streak})


@bp.get("/")
@jwt_required()
def list_checkins():
    uid = get_jwt_identity()
    date_from = request.args.get("from")
    date_to = request.args.get("to")
    if not date_from or not date_to:
        return jsonify({"error": "Query params from and to (YYYY-MM-DD) are required."}), 400

    db = get_db()
    q = {"user_id": uid, "date": {"$gte": date_from[:10], "$lte": date_to[:10]}}
    items = list(db.daily_checkins.find(q, {"_id": 0}).sort("date", 1))
    for i in items:
        if i.get("updated_at"):
            i["updated_at"] = i["updated_at"].isoformat()
        if i.get("created_at"):
            i["created_at"] = i["created_at"].isoformat()
    return jsonify({"checkins": items})
