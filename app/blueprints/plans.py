from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.db import get_db
from app.services.openai_plan import generate_weekly_plan
from app.services.timezone_util import get_zoneinfo


bp = Blueprint("plans", __name__, url_prefix="/plan")

PLAN_LENGTH_DAYS = 7


def _parse_iso_d(s: str) -> date:
    return date.fromisoformat(s[:10])


@bp.post("/generate")
@jwt_required()
def generate():
    uid = get_jwt_identity()
    db = get_db()
    profile = db.profiles.find_one({"user_id": uid})
    if not profile or not profile.get("onboarding_completed"):
        return jsonify({"error": "Complete onboarding before generating a plan."}), 400
    if not profile.get("goal"):
        return jsonify({"error": "Set a goal before generating a plan."}), 400

    tz_name = profile.get("timezone") or "UTC"
    today = datetime.now(get_zoneinfo(tz_name)).date()

    # Plan window: exactly 7 days starting today (in user TZ), not Monday week.
    plan_start = today
    week_key = plan_start.isoformat()
    goal = profile.get("goal", "")
    questionnaire = profile.get("questionnaire") or {}

    force = request.args.get("refresh", "").lower() in ("1", "true", "yes")
    existing = db.weekly_plans.find_one({"user_id": uid, "week_start": week_key})
    if existing and existing.get("plan") and not force:
        return jsonify(
            {
                "week_start": week_key,
                "plan": existing.get("plan"),
                "cached": True,
                "message": "You already have a plan for today. Add ?refresh=true to generate again (uses another API call).",
            }
        )

    try:
        plan_json = generate_weekly_plan(goal, questionnaire, plan_start)
    except Exception as e:
        return jsonify({"error": str(e) or "Plan generation failed."}), 502

    now = datetime.now(timezone.utc)
    model = current_app.config.get("OPENAI_MODEL", "gpt-4o-mini")

    db.weekly_plans.update_one(
        {"user_id": uid, "week_start": week_key},
        {
            "$set": {
                "user_id": uid,
                "week_start": week_key,
                "plan": plan_json,
                "model": model,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )

    return jsonify(
        {
            "week_start": week_key,
            "plan": plan_json,
            "cached": False,
        }
    )


@bp.get("/current")
@jwt_required()
def current_plan():
    uid = get_jwt_identity()
    db = get_db()
    profile = db.profiles.find_one({"user_id": uid}) or {}
    tz_name = profile.get("timezone") or "UTC"
    today = datetime.now(get_zoneinfo(tz_name)).date()

    all_plans = list(
        db.weekly_plans.find({"user_id": uid}).sort("week_start", -1)
    )
    doc = None
    for p in all_plans:
        try:
            start = _parse_iso_d(p["week_start"])
        except (TypeError, ValueError):
            continue
        end = start + timedelta(days=PLAN_LENGTH_DAYS - 1)
        if start <= today <= end:
            doc = p
            break
    if not doc and all_plans:
        doc = all_plans[0]
    if not doc:
        return jsonify({"week_start": None, "plan": None})

    doc.pop("_id", None)
    return jsonify(
        {
            "week_start": doc.get("week_start"),
            "plan": doc.get("plan"),
            "model": doc.get("model"),
            "updated_at": doc.get("updated_at").isoformat()
            if doc.get("updated_at")
            else None,
        }
    )


@bp.delete("/")
@jwt_required()
def delete_plans():
    """Remove all stored meal plans for this user so they can change diet details and make a new plan."""
    uid = get_jwt_identity()
    db = get_db()
    result = db.weekly_plans.delete_many({"user_id": uid})
    return jsonify({"deleted": result.deleted_count})
