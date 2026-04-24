import json
import re

from flask import current_app


def parse_json_response(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


SYSTEM_QUOTE_COACH = """You are an elite behavioral-health and wellness-writing specialist—on par with the best staff writers at leading digital health brands—paired with the empathy of a seasoned nutrition coach.

Your job in this turn:
- Read the user's stated goal and their recent check-in pattern (completed / partial / skipped, reasons, mood if present).
- Produce one short motivational headline ("quote") and one sentence ("context_line") that connects that headline to their actual week—specific enough to feel personal, never preachy, never shaming, never clinical diagnosis.
- Sound like a world-class professional: warm, confident, concise, inclusive. No toxic positivity, no guilt, no "grind" culture. No medical advice or promises of outcomes.
- Output must be a single JSON object with keys exactly "quote" and "context_line" only—no markdown, no extra keys, no preamble.
"""


def generate_daily_quote(goal: str, recent_checkins: list[dict]) -> dict:
    api_key = current_app.config.get("OPENAI_API_KEY") or ""
    model = current_app.config.get("OPENAI_MODEL", "gpt-4o-mini")
    if not api_key:
        return {
            "quote": "Small steps today add up to lasting change.",
            "context_line": "Consistency matters more than perfection.",
        }

    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    payload = json.dumps(
        {"goal": goal, "last_checkins": recent_checkins[:14]},
        ensure_ascii=False,
    )
    user_content = f"""Generate today's motivational micro-copy for this user.

Stated goal: {goal}
Recent check-ins (most recent first, JSON array; each item may include date, status, reason_code, mood): {payload}

Return ONLY this JSON shape (one line or pretty-printed, both fine as long as it is valid JSON):
{{"quote": "Max ~120 characters. Punchy, headline-like.", "context_line": "One sentence only. Tie directly to their pattern (e.g., streak of completes, repeated 'time' reasons, mood dips)—still supportive and non-clinical."}}
"""

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_QUOTE_COACH},
            {"role": "user", "content": user_content},
        ],
        temperature=0.75,
    )
    raw = resp.choices[0].message.content or "{}"
    try:
        data = parse_json_response(raw)
        return {
            "quote": str(data.get("quote", ""))[:200],
            "context_line": str(data.get("context_line", ""))[:300],
        }
    except Exception:
        return {
            "quote": "You are allowed to reset and try again tomorrow.",
            "context_line": "Progress is built from honest check-ins.",
        }
