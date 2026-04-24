from datetime import datetime, timezone

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.db import get_db
from app.services.plan_active import user_has_active_plan

bp = Blueprint("users", __name__)


def _user_oid(user_id: str) -> ObjectId:
    return ObjectId(user_id)


@bp.get("/me/streak")
@jwt_required()
def me_streak():
    """Lightweight streak for nav badges — does not call OpenAI or build dashboard."""
    uid = get_jwt_identity()
    db = get_db()
    row = db.user_stats.find_one({"user_id": uid}, {"current_streak": 1})
    return jsonify({"current_streak": row.get("current_streak", 0) if row else 0})


@bp.get("/me")
@jwt_required()
def me():
    uid = get_jwt_identity()
    db = get_db()
    user = db.users.find_one({"_id": _user_oid(uid)})
    if not user:
        return jsonify({"error": "User not found."}), 404

    profile = db.profiles.find_one({"user_id": uid}) or {}
    tz = user.get("timezone") or profile.get("timezone") or "UTC"
    return jsonify(
        {
            "id": uid,
            "email": user["email"],
            "display_name": user.get("display_name", "Member"),
            "timezone": tz,
            "leaderboard_opt_in": user.get("leaderboard_opt_in", True),
            "onboarding_completed": profile.get("onboarding_completed", False),
            "goal": profile.get("goal"),
            "questionnaire": profile.get("questionnaire") or {},
            "has_active_plan": user_has_active_plan(db, uid, tz),
        }
    )


@bp.put("/me")
@jwt_required()
def update_me():
    uid = get_jwt_identity()
    data = request.get_json(silent=True) or {}
    db = get_db()

    updates = {}
    if "display_name" in data and isinstance(data["display_name"], str):
        updates["display_name"] = data["display_name"].strip()[:80] or "Member"
    if "timezone" in data and isinstance(data["timezone"], str):
        updates["timezone"] = data["timezone"].strip()[:64] or "UTC"
    if "leaderboard_opt_in" in data and isinstance(data["leaderboard_opt_in"], bool):
        updates["leaderboard_opt_in"] = data["leaderboard_opt_in"]

    if updates:
        db.users.update_one({"_id": _user_oid(uid)}, {"$set": updates})
        if "display_name" in updates:
            db.user_stats.update_one(
                {"user_id": uid},
                {"$set": {"display_name": updates["display_name"], "updated_at": datetime.now(timezone.utc)}},
            )
        if "leaderboard_opt_in" in updates:
            db.user_stats.update_one(
                {"user_id": uid},
                {"$set": {"leaderboard_opt_in": updates["leaderboard_opt_in"], "updated_at": datetime.now(timezone.utc)}},
            )
        if "timezone" in updates:
            db.profiles.update_one(
                {"user_id": uid},
                {"$set": {"timezone": updates["timezone"], "updated_at": datetime.now(timezone.utc)}},
                upsert=False,
            )

    return me()
