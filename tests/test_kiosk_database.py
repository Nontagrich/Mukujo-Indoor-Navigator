"""Tests for the SQLite content store itself (DATABASE_MIGRATION_PLAN.md): the answer
cache actually skips the LLM on a repeat question, and promotions/events respect real
starts_at/ends_at windows instead of always showing whatever was first in a static list.
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from fastapi.testclient import TestClient

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api
from Routing_Map_Prototype.scripts.content_db import ContentDB

client = TestClient(api.app)
TENANTS = [tenant for tenant in api.tools.mock_directory["tenants"] if tenant.get("route_enabled")]


def ask(text, language="th", session_id=None):
    body = {"text": text, "language": language}
    if session_id:
        body["session_id"] = session_id
    return client.post("/api/ask", json=body).json()


# ---- answer cache: the actual LLM speed mechanism ----


def test_repeat_question_skips_llm_via_cache(monkeypatch):
    monkeypatch.setattr(api.tools.llm, "enabled", True)
    call_count = {"n": 0}

    def fake_chat(system, messages):
        call_count["n"] += 1
        return f"LLM ANSWER #{call_count['n']}"

    monkeypatch.setattr(api.tools.llm, "chat", fake_chat)
    # A tenant not exercised by test_kiosk_api.py's own LLM tests (TENANTS[0]/[1]) — the
    # cache is intentionally cross-session, so reusing one of those would collide with
    # cached state left by an unrelated test (see the fix in test_kiosk_api.py).
    tenant = TENANTS[2]
    text = f"{tenant['display_name']} เปิดกี่โมง"

    first = ask(text, session_id="db-cache-test-a")
    second = ask(text, session_id="db-cache-test-b")

    assert call_count["n"] == 1, "second call should have been a cache hit, not a second LLM call"
    assert first["answer_text"] == second["answer_text"] == "LLM ANSWER #1"
    assert first["llm_used"] is True
    assert second["llm_used"] is True


def test_contextual_followup_is_not_cached(monkeypatch):
    """Caching is scoped to context-free turns (empty session history) — a genuine
    multi-turn follow-up must still call the LLM every time, since prior turns can change
    what the model says."""
    monkeypatch.setattr(api.tools.llm, "enabled", True)
    call_count = {"n": 0}

    def fake_chat(system, messages):
        call_count["n"] += 1
        return f"LLM ANSWER #{call_count['n']}"

    monkeypatch.setattr(api.tools.llm, "chat", fake_chat)
    tenant = TENANTS[3]
    session_id = "db-cache-test-contextual"
    # Seeds session history. Also LLM-phrased itself (route answers get a summary sentence
    # too), so it bumps call_count — the assertion below measures the delta after this
    # point, not a hardcoded total, so it doesn't depend on that incidental fact.
    ask(f"พาไป {tenant['display_name']}", session_id=session_id)
    seeded_count = call_count["n"]
    text = f"{tenant['display_name']} เปิดกี่โมง"
    first = ask(text, session_id=session_id)
    second = ask(text, session_id=session_id)
    assert call_count["n"] == seeded_count + 2, "turns with prior session history must never be served from cache"
    assert first["llm_used"] is True and second["llm_used"] is True


def test_answer_cache_invalidated_when_content_changes(tmp_path):
    db = ContentDB(tmp_path / "cache_version.db")
    db.import_tenant({"unit_id": "unit_x", "display_name": "Test Shop"})
    version1 = db.data_version()
    key1 = f"tenant_info|unit_x|th|{version1}"
    db.cache_put(key1, "stale answer", version1)
    assert db.cache_get(key1) == "stale answer"

    db.import_promotion("unit_x", "New promo!", "New promo!")  # a real content write
    version2 = db.data_version()
    assert version2 != version1
    # Callers always build the cache key from the *current* version, so version1's key is
    # never looked up again in practice; writing anything under version2 also physically
    # sweeps it out (see ContentDB.cache_put).
    db.cache_put(f"tenant_info|unit_x|th|{version2}", "fresh answer", version2)
    assert db.cache_get(key1) is None


# ---- promotions: real validity windows ----


def test_expired_promotion_excluded_from_active_list(tmp_path):
    db = ContentDB(tmp_path / "promo_expired.db")
    db.import_tenant({"unit_id": "unit_a", "display_name": "Shop A"})
    db.import_tenant({"unit_id": "unit_b", "display_name": "Shop B"})
    now = datetime.now()
    db.import_promotion(
        "unit_a", "Expired promo", "Expired promo",
        starts_at=(now - timedelta(days=10)).isoformat(timespec="seconds"),
        ends_at=(now - timedelta(days=1)).isoformat(timespec="seconds"),
    )
    db.import_promotion("unit_b", "Always-on promo", "Always-on promo")

    active_ids = {row["unit_id"] for row in db.get_active_promotions()}
    assert "unit_a" not in active_ids
    assert "unit_b" in active_ids


def test_future_promotion_excluded_until_it_starts(tmp_path):
    db = ContentDB(tmp_path / "promo_future.db")
    db.import_tenant({"unit_id": "unit_c", "display_name": "Shop C"})
    now = datetime.now()
    db.import_promotion(
        "unit_c", "Not yet live", "Not yet live",
        starts_at=(now + timedelta(days=5)).isoformat(timespec="seconds"),
        ends_at=(now + timedelta(days=10)).isoformat(timespec="seconds"),
    )
    active_ids = {row["unit_id"] for row in db.get_active_promotions()}
    assert "unit_c" not in active_ids


# ---- events: real starts_at/ends_at instead of a static list ----


def test_event_today_sorts_before_event_next_month(tmp_path):
    db = ContentDB(tmp_path / "events_sort.db")
    now = datetime.now()
    db.import_event(
        name_th="เดือนหน้า", name_en="Next month", where_th="A", where_en="A",
        starts_at=(now + timedelta(days=30)).isoformat(timespec="seconds"),
        ends_at=(now + timedelta(days=31)).isoformat(timespec="seconds"),
    )
    db.import_event(
        name_th="วันนี้", name_en="Today", where_th="B", where_en="B",
        starts_at=now.isoformat(timespec="seconds"),
        ends_at=(now + timedelta(hours=2)).isoformat(timespec="seconds"),
    )
    events = db.get_active_events(limit=4)
    assert [event["name_en"] for event in events] == ["Today", "Next month"]


def test_past_event_excluded_from_active_list(tmp_path):
    db = ContentDB(tmp_path / "events_past.db")
    now = datetime.now()
    db.import_event(
        name_th="จบแล้ว", name_en="Already over", where_th="A", where_en="A",
        starts_at=(now - timedelta(days=10)).isoformat(timespec="seconds"),
        ends_at=(now - timedelta(days=9)).isoformat(timespec="seconds"),
    )
    assert db.get_active_events(limit=4) == []
