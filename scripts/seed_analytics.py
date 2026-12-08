#!/usr/bin/env python3
"""Seed the analytics_events table with realistic demo traffic so the admin dashboard
looks alive in pitches. Inserts ~N records spread over the past days with mall-shaped
patterns: lunch/evening peaks, mostly-Thai queries, a believable intent mix, and a
handful of recurring unanswered queries (the dashboard's most interesting row).

Usage: python scripts/seed_analytics.py [--records 400] [--days 7] [--fresh]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from content_db import ContentDB  # noqa: E402

MOCK_DIRECTORY = ROOT / "data_processed" / "mock_venue_directory.json"

# Mall traffic by hour (10:00-22:00 operating hours, lunch + after-work peaks).
HOUR_WEIGHTS = {10: 3, 11: 6, 12: 10, 13: 9, 14: 6, 15: 5, 16: 5, 17: 7, 18: 10, 19: 9, 20: 6, 21: 3}

INTENT_MIX = [
    ("route", 30), ("recommendation", 18), ("search", 15), ("promotion", 10),
    ("tenant_info", 8), ("activity", 6), ("facility", 5), ("venue_info", 3),
    ("greeting", 2), ("report_issue", 2), ("thanks", 1), ("capabilities", 1),
]

QUERIES = {
    "route": ["พาไป {place}", "{place} อยู่ตรงไหน", "ไป {place} ยังไง", "route to {place}", "take me to {place}"],
    "recommendation": ["แนะนำร้านอาหารหน่อย", "อยากกินของหวาน", "ซื้อของขวัญให้ลูกสาว", "recommend a cafe", "I want to eat something sweet"],
    "search": ["ร้านกาแฟ", "ร้านหนังสือ", "เสื้อผ้าผู้ชาย", "coffee", "sushi"],
    "promotion": ["มีโปรโมชั่นอะไรบ้าง", "โปรวันนี้", "what promotions are available"],
    "tenant_info": ["{place} เปิดกี่โมง", "{place} ปิดกี่โมง", "what time does {place} open"],
    "activity": ["มีกิจกรรมอะไรบ้าง", "งานอีเวนต์วันนี้", "any events today"],
    "facility": ["ห้องน้ำอยู่ไหน", "ลิฟต์", "restroom", "ATM อยู่ไหน"],
    "venue_info": ["ห้างเปิดกี่โมง", "ที่จอดรถ", "what are the mall hours"],
    "greeting": ["สวัสดี", "hello"],
    "report_issue": ["แจ้งปัญหาห้องน้ำสกปรก", "ไฟดับที่โซน B", "escalator is broken"],
    "thanks": ["ขอบคุณ", "thank you"],
    "capabilities": ["ทำอะไรได้บ้าง", "what can you do"],
}

# Recurring misses — what visitors wanted that the mall/data doesn't have. These make the
# "unanswered" panel tell a story ("40 people asked for a pharmacy").
UNANSWERED = ["ร้านขายยา", "pharmacy", "โรงหนัง", "cinema", "ธนาคารกรุงเทพ", "ร้านทอง", "food delivery pickup"]


def load_place_names() -> list[str]:
    data = json.loads(MOCK_DIRECTORY.read_text(encoding="utf-8"))
    return [t["display_name"] for t in data["tenants"] if t.get("route_enabled")]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=int, default=400)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--fresh", action="store_true", help="wipe the existing log first")
    args = parser.parse_args()

    places = load_place_names()
    now = datetime.now()
    intents = [name for name, _ in INTENT_MIX]
    weights = [weight for _, weight in INTENT_MIX]
    hours = list(HOUR_WEIGHTS)
    hour_weights = list(HOUR_WEIGHTS.values())

    records = []
    session_id = None
    session_left = 0
    for _ in range(args.records):
        if session_left <= 0:
            session_id = str(uuid.uuid4())
            session_left = random.choice([1, 1, 2, 2, 3])
        session_left -= 1

        day_offset = random.randint(0, args.days - 1)
        hour = random.choices(hours, weights=hour_weights)[0]
        ts = (now - timedelta(days=day_offset)).replace(hour=hour, minute=random.randint(0, 59), second=random.randint(0, 59))
        intent = random.choices(intents, weights=weights)[0]
        place = random.choice(places)
        no_result = intent in ("route", "recommendation", "search") and random.random() < 0.09
        query = random.choice(UNANSWERED) if no_result else random.choice(QUERIES[intent]).format(place=place)
        language = "en" if any(ch.isascii() and ch.isalpha() for ch in query[:4]) else "th"
        result_count = 0 if no_result else (1 if intent in ("route", "tenant_info") else random.randint(1, 5))
        records.append({
            "ts": ts.isoformat(timespec="seconds"),
            "hour": hour,
            "session_id": session_id,
            "language": language,
            "query": query,
            "intent": intent,
            "action": "show_units" if intent == "recommendation" and not no_result else None,
            "llm_used": random.random() < 0.55,
            "result_count": result_count,
            "top_place_id": None if no_result or result_count == 0 else "unit_seed",
            "top_place_name": None if no_result or result_count == 0 else place,
            "no_result": no_result,
            "seeded": True,
        })

    records.sort(key=lambda record: record["ts"])
    db = ContentDB()
    if args.fresh:
        db.clear_analytics()
    for record in records:
        db.log_ask_turn(record)
    print(f"wrote {len(records)} demo records -> {db.path}")


if __name__ == "__main__":
    main()
