"""IANA timezone helpers. Windows Store Python needs the ``tzdata`` package."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

# Deprecated / legacy names browsers may still emit
_TZ_ALIASES = {
    "asia/calcutta": "Asia/Kolkata",
    "asia/saigon": "Asia/Ho_Chi_Minh",
    "asia/chongqing": "Asia/Shanghai",
    "asia/harbin": "Asia/Shanghai",
    "asia/kashgar": "Asia/Urumqi",
}


def resolve_tz_key(tz_name: str | None) -> str:
    raw = (tz_name or "UTC").strip() or "UTC"
    alias = _TZ_ALIASES.get(raw.lower())
    return alias if alias else raw


def get_zoneinfo(tz_name: str | None) -> ZoneInfo:
    """Return ZoneInfo, falling back to UTC if the name is unknown or invalid."""
    key = resolve_tz_key(tz_name)
    try:
        return ZoneInfo(key)
    except Exception:
        try:
            return ZoneInfo("UTC")
        except Exception:
            # Last resort when tzdata is completely missing (should not happen if tzdata is installed)
            raise RuntimeError(
                "Time zone data missing. Install the 'tzdata' package: pip install tzdata"
            ) from None


def now_local_date_iso(tz_name: str | None) -> str:
    """Today's calendar date in the user's zone as YYYY-MM-DD."""
    try:
        return datetime.now(get_zoneinfo(tz_name)).date().isoformat()
    except RuntimeError:
        return datetime.now(timezone.utc).date().isoformat()
