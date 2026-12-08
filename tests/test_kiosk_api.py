"""API tests for the Mukujo kiosk. The Ollama client is mocked; no LLM server needed."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from fastapi.testclient import TestClient

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api
from Routing_Map_Prototype.scripts.kiosk_llm import resolve_ordinal_index, sanitize_answer

client = TestClient(api.app)

MOCK_DIRECTORY = json.loads(
    (ROOT / "data_processed" / "mock_venue_directory.json").read_text(encoding="utf-8")
)
TENANTS = [tenant for tenant in MOCK_DIRECTORY["tenants"] if tenant.get("route_enabled")]


def test_health_reports_llm_state():
    response = client.get("/api/health").json()
    assert response["status"] == "ok"
    assert isinstance(response["llm_enabled"], bool)
    assert response["places"] > 0


def test_search_fuzzy_returns_results():
    response = client.get("/api/search", params={"q": "sefora", "limit": 3}).json()
    assert response["status"] == "found"
    assert response["results"]


def test_search_exact_mock_display_name():
    tenant = TENANTS[0]
    response = client.get("/api/search", params={"q": tenant["display_name"], "limit": 3}).json()
    assert response["results"]
    assert response["results"][0]["id"] == tenant["unit_id"]


def test_expand_query_does_not_false_match_short_synonym_substring():
    """'ยา' (medicine) must not fire from inside unrelated words like 'อยาก' (want)."""
    expanded = api.expand_query("ฉันอยากซื้อของขวัญให้ลูกสาว")
    assert "pharmacy" not in expanded
    assert "medicine" not in expanded


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("พาไป Sephora", "route"),
        ("route to sefora", "route"),
        ("Take me to Cultura Books", "route"),
        ("Sephora เปิดกี่โมง", "tenant_info"),
        ("what time does it open", "tenant_info"),
        ("มีโปรโมชั่นอะไรบ้าง", "promotion"),
        ("แนะนำร้านอาหารหน่อย", "recommendation"),
        ("recommend a cafe", "recommendation"),
        ("ห้องน้ำอยู่ไหน", "route"),
        ("ไปห้องน้ำยังไง", "facility"),
        ("Sephora", "search"),
    ],
)
def test_classify_intent(text, expected):
    assert api.classify_intent(api.normalize_text(text)) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ร้านที่สอง", 1),
        ("แล้วอันแรกล่ะ", 0),
        ("the second one", 1),
        ("number 3", 2),
        ("Sephora", None),
    ],
)
def test_resolve_ordinal_index(text, expected):
    assert resolve_ordinal_index(text) == expected


def ask(text, language="th", session_id=None):
    body = {"text": text, "language": language}
    if session_id:
        body["session_id"] = session_id
    return client.post("/api/ask", json=body).json()


def test_ask_route_by_mock_name():
    tenant = TENANTS[0]
    response = ask(f"route to {tenant['display_name']}", language="en")
    assert response["intent"] == "route"
    assert response["route"]["status"] == "ok"
    assert response["route"]["to"]["id"] == tenant["unit_id"]
    assert response["route"]["line_groups"]
    assert response["llm_used"] is False


def test_ask_tenant_info_hours():
    tenant = TENANTS[0]
    response = ask(f"{tenant['display_name']} เปิดกี่โมง")
    assert response["intent"] == "tenant_info"
    assert response["places"][0]["id"] == tenant["unit_id"]
    assert tenant["opening_hours"] in response["answer_text"]


def test_ask_follow_up_ordinal_uses_session():
    session_id = "test-session-ordinal"
    first = ask("แนะนำร้านอาหารหน่อย", session_id=session_id)
    assert first["intent"] == "recommendation"
    assert len(first["places"]) >= 2
    second_place = first["places"][1]
    follow_up = ask("ร้านที่สองเปิดกี่โมง", session_id=session_id)
    assert follow_up["intent"] == "tenant_info"
    assert follow_up["places"][0]["id"] == second_place["id"]


def test_ask_without_session_id_still_works():
    response = ask("แนะนำร้านกาแฟ")
    assert response["answer_text"]


def test_ask_thai_sentence_product_word_finds_fashion():
    response = ask("ฉันอยากซื้อกางเกงพอจะแนะนำร้านได้ไหม")
    assert response["intent"] == "recommendation"
    assert response["places"]
    assert any(place["category"] == "fashion" for place in response["places"][:3])


def test_llm_composes_answer_when_enabled(monkeypatch):
    monkeypatch.setattr(api.tools.llm, "enabled", True)
    monkeypatch.setattr(api.tools.llm, "chat", lambda system, messages: "MOCK LLM ANSWER")
    tenant = TENANTS[0]
    response = ask(f"{tenant['display_name']} เปิดกี่โมง", session_id="test-session-llm")
    assert response["answer_text"] == "MOCK LLM ANSWER"
    assert response["llm_used"] is True


def test_llm_failure_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(api.tools.llm, "enabled", True)
    monkeypatch.setattr(api.tools.llm, "chat", lambda system, messages: None)
    # A different tenant than test_llm_composes_answer_when_enabled: that test caches a
    # successful "MOCK LLM ANSWER" for TENANTS[0], and the answer cache is intentionally
    # cross-session (see DATABASE_MIGRATION_PLAN.md Phase C) — reusing the same tenant here
    # would legitimately hit that cache instead of exercising the failure-fallback path.
    tenant = TENANTS[1]
    response = ask(f"{tenant['display_name']} เปิดกี่โมง")
    assert response["llm_used"] is False
    assert response["answer_text"]


def test_recommendation_answer_is_locked_from_llm_rewrite(monkeypatch):
    """Regression guard: recommendation answers must stay a direct deterministic template,
    never LLM-paraphrased into something vague like the reported 'แว่นตาและสุขภาพ' answer."""
    monkeypatch.setattr(api.tools.llm, "enabled", True)
    monkeypatch.setattr(api.tools.llm, "chat", lambda system, messages: "MOCK LLM ANSWER")
    response = ask("ฉันอยากซื้อของขวัญให้ลูกสาว มีร้านไหนแนะนำไหม", session_id="test-session-lock")
    assert response["intent"] == "recommendation"
    assert response["llm_used"] is False
    assert response["answer_text"] != "MOCK LLM ANSWER"
    assert any(place["category"] == "kids" for place in response["places"][:3])


def test_gift_for_daughter_recommends_kids_not_unrelated_categories():
    response = ask("ฉันอยากซื้อของขวัญให้ลูกสาว มีร้านไหนแนะนำไหม")
    assert response["places"]
    top_categories = {place["category"] for place in response["places"][:3]}
    assert "kids" in top_categories
    assert "optical" not in top_categories
    assert "health" not in top_categories


def test_ask_response_has_no_internal_payload():
    response = ask("แนะนำร้านอาหารหน่อย")
    assert "tool_payload" not in response


def test_sanitize_answer_cuts_leaked_instructions():
    leaked = "ร้านเกรน แฟชั่น ชั้น C มีกางเกงให้เลือกครับ ห้ามใช้ Markdown ห้ามใส่แท็ก think"
    assert sanitize_answer(leaked) == "ร้านเกรน แฟชั่น ชั้น C มีกางเกงให้เลือกครับ"


def test_sanitize_answer_keeps_clean_text():
    clean = "Beauty Hall เปิดเวลา 10:00 ถึง 22:00 ครับ"
    assert sanitize_answer(clean) == clean


def test_sanitize_answer_strips_think_tags():
    assert sanitize_answer("<think>reasoning</think>สวัสดีครับ") == "สวัสดีครับ"


def test_sanitize_answer_strips_markdown_bold():
    assert sanitize_answer("Try **Waffle Station** in Zone D.") == "Try Waffle Station in Zone D."


# --- New intents (unit page + 6 intents) ---


def test_classify_intent_promotion():
    assert api.classify_intent(api.normalize_text("มีโปรโมชั่นอะไรบ้าง")) == "promotion"
    assert api.classify_intent(api.normalize_text("promotions today?")) == "promotion"


def test_classify_intent_activity():
    assert api.classify_intent(api.normalize_text("มีกิจกรรมอะไรบ้าง")) == "activity"
    assert api.classify_intent(api.normalize_text("what events are on?")) == "activity"


def test_promotion_general_overview():
    response = ask("มีโปรโมชั่นอะไรบ้าง")
    assert response["intent"] == "promotion"
    assert response["action"] == "show_detail"
    assert len(response["places"]) == 3
    assert "โปรโมชั่น" in response["answer_text"]


def test_promotion_specific_shop():
    # "Sephora" is an alias of the Beauty Hall unit, so that's the resolved place.
    response = ask("Sephora มีโปรโมชั่นไหม")
    assert response["intent"] == "promotion"
    assert response["places"] and response["places"][0]["name"] == "Beauty Hall"
    assert response["action"] == "show_route"
    assert response["route"] and response["route"]["status"] == "ok"


def test_activity_lists_events():
    response = ask("มีกิจกรรมอะไรบ้าง")
    assert response["intent"] == "activity"
    # Activities pop a detail card list (date + place + description), not the photo-only
    # suggestion tray — but still as non-routable "activity" cards, not directory places.
    assert response["action"] == "show_detail"
    assert response["places"]
    assert all(place["kind"] == "activity" for place in response["places"])
    assert all(place["can_route"] is False for place in response["places"])
    assert "DIY" in response["answer_text"] or "Workshop" in response["answer_text"]


def test_recommendation_sets_show_units():
    response = ask("อยากกินแซลมอน ร้านไหนมี")
    assert response["intent"] == "recommendation"
    assert response["action"] == "show_units"
    assert len(response["places"]) > 0


def test_route_sets_show_route():
    response = ask("พาไป Sephora")
    assert response["intent"] == "route"
    assert response["action"] == "show_route"
    assert response["route"] and response["route"]["status"] == "ok"


def test_tenant_info_sets_show_route():
    response = ask("Beauty Hall เปิดกี่โมง")
    assert response["intent"] == "tenant_info"
    assert response["action"] == "show_route"
    assert response["route"] and response["route"]["status"] == "ok"


def test_directory_groups_by_category():
    directory = api.tools.get_directory("th")
    assert "categories" in directory
    categories = directory["categories"]
    assert len(categories) > 0
    # Fashion should be the most shops
    fashion = next((c for c in categories if c["key"] == "fashion"), None)
    assert fashion is not None
    assert fashion["count"] == 32
    assert len(fashion["units"]) == 32
    # Each unit should have id, name, level
    for unit in fashion["units"][:3]:
        assert "id" in unit
        assert "name" in unit
        assert "level" in unit


# --- Phase 2: config + Thai segmentation ---


def test_language_config_loaded():
    assert "กางเกง" in api.QUERY_SYNONYMS
    assert "sephora" in api.NAME_ALIASES
    assert api.INTENT_WORDS["route"]
    assert api.facility_category(api.normalize_text("ห้องน้ำอยู่ไหน")) == "toilet restroom wc bathroom"


def test_tokenize_query_segments_thai_sentence():
    if api.thai_word_tokenize is None:
        pytest.skip("pythainlp not installed")
    tokens = api.tokenize_query("ฉันอยากซื้อกางเกงพอจะแนะนำร้านได้ไหม")
    assert api.compact_text("กางเกง") in [api.compact_text(t) for t in tokens]
    assert api.compact_text("ฉัน") not in [api.compact_text(t) for t in tokens]


def test_tokenize_query_keeps_tokens_when_all_stopwords():
    tokens = api.tokenize_query("ไปไหน")
    assert tokens


# --- Phase 3: turn-by-turn ---


def test_detect_turns_square_corner():
    # north then east: one right turn at the corner
    points = [[100.0, 13.0], [100.0, 13.0002], [100.0004, 13.0002]]
    turns = api.detect_turns(points)
    assert len(turns) == 1
    assert turns[0]["delta"] > 0


def test_merge_turns_cancels_zigzag():
    # right then immediate left within a few meters: net straight, no step
    points = [
        [100.0, 13.0],
        [100.0, 13.00005],
        [100.00003, 13.00005],
        [100.00003, 13.0001],
        [100.00003, 13.0002],
    ]
    turns = api.detect_turns(points)
    assert len(turns) >= 2
    merged = api.merge_turns(points, turns)
    assert merged == []


def test_route_steps_have_turns_and_destination():
    route = api.tools.get_route("unit_107", "unit_061", language="th")
    steps = route["description"]["steps"]
    assert steps[0].startswith("เริ่มจาก")
    assert any("เลี้ยว" in step for step in steps)
    assert route["to"]["name"] in steps[-1]
    route_en = api.tools.get_route("unit_107", "unit_061", language="en")
    steps_en = route_en["description"]["steps"]
    assert steps_en[0].startswith("Start at")
    assert any("turn" in step.lower() for step in steps_en)
