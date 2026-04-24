from datetime import datetime, timezone

import bcrypt
from bson import ObjectId
from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token

from app.db import get_db

bp = Blueprint("auth", __name__, url_prefix="/auth")


def _hash_password(password: str) -> bytes:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())


def _check_password(password: str, hashed: bytes) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed)


@bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    display_name = (data.get("display_name") or "").strip() or "Member"

    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters."}), 400

    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError:
        return jsonify({"error": "Invalid email address."}), 400

    db = get_db()
    if db.users.find_one({"email": email}):
        return jsonify({"error": "Email already registered."}), 409

    pw_hash = _hash_password(password)
    now = datetime.now(timezone.utc)
    result = db.users.insert_one(
        {
            "email": email,
            "password_hash": pw_hash,
            "display_name": display_name,
            "created_at": now,
            "timezone": "UTC",
            "leaderboard_opt_in": True,
        }
    )
    user_id = str(result.inserted_id)

    db.profiles.insert_one(
        {
            "user_id": user_id,
            "goal": None,
            "questionnaire": {},
            "onboarding_completed": False,
            "timezone": "UTC",
            "updated_at": now,
        }
    )
    db.user_stats.insert_one(
        {
            "user_id": user_id,
            "display_name": display_name,
            "current_streak": 0,
            "leaderboard_opt_in": True,
            "updated_at": now,
        }
    )

    token = create_access_token(identity=user_id)
    return (
        jsonify(
            {
                "access_token": token,
                "user": {"id": user_id, "email": email, "display_name": display_name},
            }
        ),
        201,
    )


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    db = get_db()
    user = db.users.find_one({"email": email})
    if not user or not _check_password(password, user["password_hash"]):
        return jsonify({"error": "Invalid email or password."}), 401

    user_id = str(user["_id"])
    token = create_access_token(identity=user_id)
    return jsonify(
        {
            "access_token": token,
            "user": {
                "id": user_id,
                "email": user["email"],
                "display_name": user.get("display_name", "Member"),
            },
        }
    )
