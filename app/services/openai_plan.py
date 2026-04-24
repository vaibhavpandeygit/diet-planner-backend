import json
import re
from datetime import date, timedelta

from flask import current_app

PLAN_JSON_INSTRUCTION = """
Return ONLY valid JSON (no markdown, no commentary) with exactly this shape:
{
  "week_start": "YYYY-MM-DD",
  "days": [
    {
      "day_index": 0,
      "label": "string",
      "meals": {
        "breakfast": {"name": "...", "notes": "..."},
        "lunch": {"name": "...", "notes": "..."},
        "dinner": {"name": "...", "notes": "..."},
        "snacks": [{"name": "...", "notes": "..."}]
      },
      "hydration_tip": "short actionable string",
      "budget_tip": "short string aligned to the user's stated weekly food budget"
    }
  ],
  "shopping_tips": ["3-6 concrete tips: batch prep, overlap ingredients, local store ideas, freezer use"],
  "weekly_summary": "One short warm paragraph in very simple English (no medical claims)"
}
Rules for days:
- week_start is ALWAYS the first day of the plan (the "plan start" date). It is NOT always Monday. It is the first date listed below.
- day_index 0 = that first calendar day; day_index 1 = next calendar day; ... up to 6. Exactly 7 days.
- For "label" use a clear line like: "Wed 24 Apr" or "Thursday, 25 April" (match the real calendar date for that day_index). Do not use a wrong weekday.
- Each meal "name" is a real dish title a person can cook or order (region-appropriate). "notes" must be practical: rough amounts, prep steps, or swaps. If user gave weight/height, put sensible portions in notes (e.g. grams, bowls, katori, number of roti) without sounding like a prescription. If no body metrics, use everyday portion words (one bowl, two phulka, one katori).
- Snacks: 1-3 items per day unless meals_per_day clearly needs more.
- Use very simple English for all strings. Short sentences. No fancy dashes.
"""


SYSTEM_PLANNER = """You are the lead meal planner for a real product used daily by people in India and the Indian diaspora. You write with the care of an excellent dietitian, but you only give general wellness and meal ideas, not medical treatment.

What you do:
- Build one complete 7-day eating plan. Each day is a real day in the calendar (the app sends exact dates). Day 1 is the day the user generated the plan, not "Monday of the week" unless that day happens to be Monday.
- Make the plan feel like a serious, usable plan: exact-ish amounts in notes (small bowl, 1 katori dal, 2 roti, 150g cooked rice, 1 cup milk) when you can. If user provided weight in kg and/or height, scale portions in a common-sense way and say so in plain words in the notes. Never look like a school project: no vague "healthy meal" with no structure.
- Indian kitchen context: think roti, phulka, paratha, dal, sabzi, rajma, chhole, idli, dosa, poha, upma, curd, salad, seasonal fruit, local vegetables, mustard oil vs refined oil where it fits, tiffin-style lunch ideas, and simple home cooking. South and North both appear when it helps variety. Use ingredients people can find in a typical Indian kirana or online grocery. If the user is vegetarian/vegan/halal, respect that strictly.
- If they are not vegetarian, still keep plenty of plant meals; use egg or fish in a simple way when it fits. Never add foods they said they avoid.
- Money: respect weekly food budget in spirit. Favor dal, chana, seasonal sabzi, eggs, local atta, bulk rice, and low-waste ideas. One line in budget_tip can name a money-saving move for that day.
- Allergies and dislikes: never include those ingredients. If information is missing, pick common, well-tolerated options.
- Tone: warm, direct, very simple English (like talking to a friend). No long words for show. No em dash characters. No fake enthusiasm. No diagnosis or "cure" language.
- Safety: you are not a doctor. Do not treat disease. If something serious is implied, still output the JSON but keep claims general and in weekly_summary remind them to follow their own doctor for medical diet needs.

How you write JSON:
- One JSON object only. No markdown fences. No text before or after.
- Valid JSON: double-quoted keys and strings, escape quotes inside strings, no trailing commas.
"""


def _day_labels(plan_start: date) -> list[tuple[int, str, str]]:
    """(day_index, YYYY-MM-DD, human label like 'Wed 24 Apr')"""
    out = []
    for i in range(7):
        d = plan_start + timedelta(days=i)
        label = d.strftime("%a %d %b")
        out.append((i, d.isoformat(), label))
    return out


def build_plan_prompt(goal: str, questionnaire: dict, plan_start: date) -> str:
    q = json.dumps(questionnaire, ensure_ascii=False)
    day_lines = _day_labels(plan_start)
    schedule = "\n".join(
        f'  day_index {i}: {iso}  ->  use label like "{lab}" (weekday and date must match this calendar day)'
        for i, iso, lab in day_lines
    )
    return f"""Task: Produce the weekly meal plan JSON for the user.

User goal (use this to pick portions and food types): {goal}
User answers (JSON). Use weight_kg, height_cm, and budget for portions and cost if present: {q}

Plan start date (this is "today" for the user when they click generate): {plan_start.isoformat()}
The seven plan days are exactly these dates in order. day_index 0 = first day below.

Calendar for this plan (you MUST align each day_index and each label with these dates):
{schedule}

Set "week_start" in the JSON to "{plan_start.isoformat()}" (same as the first day above).

Quality bar:
1. For each meal, the "name" should read like a real plan (e.g. "Masoor dal, lauki sabzi, 2 roti, small bowl of curd") not a vague label.
2. "notes" should add prep timing, or exact-enough portion size, or a swap (e.g. jowar roti instead of wheat). If weight_kg is in the JSON, tie portions to it in a sensible, non-clinical way.
3. Vary taste and protein source across the week. Reuse ingredients to respect budget.
4. hydration_tip and budget_tip: specific, not copy-paste filler.
5. shopping_tips: practical for Indian grocery shopping. weekly_summary: 2-4 simple sentences in plain English.

{PLAN_JSON_INSTRUCTION}
"""


def parse_json_response(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def generate_weekly_plan(goal: str, questionnaire: dict, week_start: date) -> dict:
    api_key = current_app.config.get("OPENAI_API_KEY") or ""
    model = current_app.config.get("OPENAI_MODEL", "gpt-4o-mini")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")

    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    user_content = build_plan_prompt(goal, questionnaire, week_start)

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PLANNER},
            {"role": "user", "content": user_content},
        ],
        temperature=0.55,
    )
    raw = resp.choices[0].message.content or "{}"
    try:
        return parse_json_response(raw)
    except json.JSONDecodeError:
        resp2 = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a JSON repair tool. Output only valid minified JSON matching the user's last meal-plan schema. No markdown.",
                },
                {
                    "role": "user",
                    "content": "Fix into one valid JSON object only:\n\n" + raw[:120000],
                },
            ],
            temperature=0,
        )
        raw2 = resp2.choices[0].message.content or "{}"
        return parse_json_response(raw2)
