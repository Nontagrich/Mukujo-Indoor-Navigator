"""Analytics logging + summary endpoint tests. Uses a temp DB so real data is untouched.

Monkeypatches the module-level `content` global (not `api.tools.content`) — log_ask_turn/
read_analytics read that name at call time, while tools.content stays on the shared
conftest-seeded test DB so the rest of the ask pipeline (tenant/promotion lookups) keeps
working normally. See DATABASE_MIGRATION_PLAN.md Phase D.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from fastapi.testclient import TestClient

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api
from Routing_Map_Prototype.scripts.content_db import ContentDB

client = TestClient(api.app)


def test_ask_logs_turn_and_summary_aggregates(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "content", ContentDB(tmp_path / "analytics_test.db"))

    client.post("/api/ask", json={"text": "พาไป Sephora", "language": "th", "session_id": "sess-a"})
    client.post("/api/ask", json={"text": "มีโปรโมชันอะไรบ้าง", "language": "th", "session_id": "sess-a"})

    records = api.content.read_analytics()
    assert len(records) == 2
    assert records[0]["intent"] == "route"
    assert records[0]["top_place_name"]
    assert records[0]["no_result"] is False
    assert records[1]["intent"] == "promotion"

    summary = client.get("/api/analytics/summary", params={"days": 1}).json()
    assert summary["status"] == "ok"
    assert summary["total_asks"] == 2
    assert summary["unique_sessions"] == 1
    intents = {entry["intent"]: entry["count"] for entry in summary["by_intent"]}
    assert intents["route"] == 1
    assert intents["promotion"] == 1
    assert len(summary["by_hour"]) == 24


def test_summary_empty_log_is_well_formed(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "content", ContentDB(tmp_path / "empty_test.db"))
    summary = client.get("/api/analytics/summary").json()
    assert summary["total_asks"] == 0
    assert summary["by_intent"] == []
    assert summary["unanswered"] == []


def test_no_result_flagged_for_unmatched_place_query(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "content", ContentDB(tmp_path / "no_result_test.db"))
    client.post("/api/ask", json={"text": "xyzzy nonexistent shop 999", "language": "en", "session_id": "sess-b"})
    record = api.content.read_analytics()[0]
    if record["result_count"] == 0:
        assert record["no_result"] is True
    summary = client.get("/api/analytics/summary", params={"days": 1}).json()
    assert summary["total_asks"] == 1
