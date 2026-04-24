from datetime import datetime, timezone

from bson import ObjectId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.db import get_db
from app.services.plan_active import user_has_active_plan

bp = Blueprint("onboarding", __name__, url_prefix="/onboarding")


@bp.get("/status")
@jwt_required()
def status():
    uid = get_jwt_identity()
    db = get_db()
    p = db.profiles.find_one({"user_id": uid})
    if not p:
        return jsonify({"error": "Profile not found."}), 404
    return jsonify(
        {
            "onboarding_completed": p.get("onboarding_completed", False),
            "goal": p.get("goal"),
            "questionnaire": p.get("questionnaire") or {},
            "timezone": p.get("timezone", "UTC"),
        }
    )


@bp.put("/")
@jwt_required()
def save_onboarding():
    uid = get_jwt_identity()
    data = request.get_json(silent=True) or {}
    db = get_db()

    goal = data.get("goal")
    questionnaire = data.get("questionnaire")
    onboarding_completed = data.get("onboarding_completed")
    tz = data.get("timezone")

    profile = db.profiles.find_one({"user_id": uid}) or {}
    tz_name = (tz if isinstance(tz, str) and tz.strip() else None) or profile.get("timezone") or "UTC"
    if user_has_active_plan(db, uid, tz_name) and any(
        k in data
        for k in ("goal", "questionnaire", "onboarding_completed", "timezone")
    ):
        return (
            jsonify(
                {
                    "error": "Delete your current plan under My plan before changing your diet details, goal, or region.",
                }
            ),
            400,
        )

    update_doc = {"updated_at": datetime.now(timezone.utc)}
    if goal is not None:
        if isinstance(goal, str):
            update_doc["goal"] = goal.strip()[:500]
    if questionnaire is not None and isinstance(questionnaire, dict):
        update_doc["questionnaire"] = questionnaire
    if isinstance(onboarding_completed, bool):
        update_doc["onboarding_completed"] = onboarding_completed
    if isinstance(tz, str) and tz.strip():
        update_doc["timezone"] = tz.strip()[:64]
        db.users.update_one(
            {"_id": ObjectId(uid)},
            {"$set": {"timezone": update_doc["timezone"]}},
        )

    db.profiles.update_one({"user_id": uid}, {"$set": update_doc})

    return status()
