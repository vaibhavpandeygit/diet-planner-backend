"""Single-flight daily quote: at most one OpenAI call per user per calendar day."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from app.services.openai_quote import generate_daily_quote

_STALE_PENDING_SEC = 120
_POLL_SEC = 4.0
_POLL_INTERVAL = 0.08
_MAX_STALE_RETRIES = 2


def _static_fallback() -> dict:
    return {
        "quote": "Small steps today add up to lasting change.",
        "context_line": "Consistency matters more than perfection.",
    }


def _pending_age_sec(doc) -> float | None:
    created = doc.get("created_at")
    if not created:
        return None
    return (datetime.now(timezone.utc) - created).total_seconds()


def _wait_for_quote(db, user_id: str, today: str) -> dict | None:
    deadline = time.monotonic() + _POLL_SEC
    while time.monotonic() < deadline:
        doc = db.daily_quotes.find_one({"user_id": user_id, "date": today})
        if doc and doc.get("quote"):
            return {
                "quote": doc["quote"],
                "context_line": doc.get("context_line") or "",
            }
        time.sleep(_POLL_INTERVAL)
    return None


def get_or_create_daily_quote(
    db,
    user_id: str,
    today: str,
    goal: str,
    recent: list,
    *,
    _stale_retries: int = 0,
) -> dict:
    doc = db.daily_quotes.find_one({"user_id": user_id, "date": today})

    if doc and doc.get("quote"):
        return {
            "quote": doc["quote"],
            "context_line": doc.get("context_line") or "",
        }

    if doc and doc.get("_pending") and not doc.get("quote"):
        age = _pending_age_sec(doc)
        if age is not None and age > _STALE_PENDING_SEC:
            db.daily_quotes.delete_one({"user_id": user_id, "date": today})
            if _stale_retries < _MAX_STALE_RETRIES:
                return get_or_create_daily_quote(
                    db, user_id, today, goal, recent, _stale_retries=_stale_retries + 1
                )
        waited = _wait_for_quote(db, user_id, today)
        if waited:
            return waited
        if doc.get("_pending"):
            db.daily_quotes.delete_one({"user_id": user_id, "date": today})
            if _stale_retries < _MAX_STALE_RETRIES:
                return get_or_create_daily_quote(
                    db, user_id, today, goal, recent, _stale_retries=_stale_retries + 1
                )
        return _static_fallback()

    try:
        db.daily_quotes.insert_one(
            {
                "user_id": user_id,
                "date": today,
                "created_at": datetime.now(timezone.utc),
                "_pending": True,
            }
        )
    except DuplicateKeyError:
        got = _wait_for_quote(db, user_id, today)
        if got:
            return got
        return _static_fallback()

    try:
        payload = generate_daily_quote(goal, recent)
        db.daily_quotes.update_one(
            {"user_id": user_id, "date": today},
            {
                "$set": {
                    "quote": payload["quote"],
                    "context_line": payload["context_line"],
                },
                "$unset": {"_pending": ""},
            },
        )
        return payload
    except Exception:
        db.daily_quotes.delete_one({"user_id": user_id, "date": today})
        raise
