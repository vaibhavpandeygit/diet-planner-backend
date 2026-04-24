from flask import Blueprint, jsonify
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.db import get_db

bp = Blueprint("leaderboard", __name__, url_prefix="/leaderboard")


@bp.get("/")
@jwt_required()
def leaderboard():
    uid = get_jwt_identity()
    db = get_db()

    top = list(
        db.user_stats.find(
            {"leaderboard_opt_in": True},
            {"_id": 0, "user_id": 1, "display_name": 1, "current_streak": 1},
        )
        .sort([("current_streak", -1), ("updated_at", -1)])
        .limit(10)
    )

    mine = db.user_stats.find_one({"user_id": uid})
    my_streak = mine.get("current_streak", 0) if mine else 0

    higher = db.user_stats.count_documents(
        {
            "leaderboard_opt_in": True,
            "current_streak": {"$gt": my_streak},
        }
    )
    my_rank = higher + 1

    for row in top:
        row["is_me"] = row.get("user_id") == uid

    return jsonify(
        {
            "top": top,
            "my_rank": my_rank,
            "my_streak": my_streak,
            "leaderboard_opt_in": mine.get("leaderboard_opt_in", True) if mine else True,
        }
    )
