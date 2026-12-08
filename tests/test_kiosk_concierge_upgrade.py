"""Regression tests for AI_CONCIERGE_UPGRADE_PLAN.md: semantic retrieval blending in
search_poi(), and the LLM query-understanding fallback in answer_kiosk_question().

All deterministic — the chat/understand/embed LLM calls are monkeypatched exactly like the
rest of the suite (api.tools.llm.<method>); no live Ollama needed. The real end-to-end
behavior (live Ollama + bge-m3) was verified manually per the plan's "live smoke" step.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from fastapi.testclient import TestClient

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api

client = TestClient(api.app)

MOCK_DIRECTORY = json.loads(
    (ROOT / "data_processed" / "mock_venue_directory.json").read_text(encoding="utf-8")
)
TENANTS = [tenant for tenant in MOCK_DIRECTORY["tenants"] if tenant.get("route_enabled")]


def ask(text, language="th", session_id=None):
    body = {"text": text, "language": language}
    if session_id:
        body["session_id"] = session_id
    return client.post("/api/ask", json=body).json()


# --- Phase 1: semantic score blending in search_poi() ---


def test_semantic_score_surfaces_result_with_zero_keyword_overlap(monkeypatch):
    """A place that shares no token/substring with the query must still be found once its
    semantic cosine clears the confidence gate — proves search_poi() actually blends the
    vector score, not just accepts one as a no-op parameter."""
    target = TENANTS[3]
    query = "zzqxxnonsensequery"

    baseline = api.tools.search_poi(query, limit=5)
    assert baseline["results"] == []  # sanity: keyword search alone finds nothing for this

    monkeypatch.setattr(api.tools, "tenant_embeddings", np.array([[1.0, 0.0]], dtype=np.float32))
    monkeypatch.setattr(api.tools, "tenant_embedding_ids", [target["unit_id"]])
    monkeypatch.setattr(api.tools.llm, "embed", lambda text: [1.0, 0.0])

    boosted = api.tools.search_poi(query, limit=5)
    assert boosted["results"]
    assert boosted["results"][0]["id"] == target["unit_id"]


def test_semantic_score_below_threshold_is_ignored(monkeypatch):
    """A weak cosine (below SEMANTIC_MIN_COSINE) must not contribute — otherwise every
    query would drag in every tenant at low relevance."""
    target = TENANTS[4]
    query = "zzqxxnonsensequerytwo"

    monkeypatch.setattr(api.tools, "tenant_embeddings", np.array([[1.0, 0.0]], dtype=np.float32))
    monkeypatch.setattr(api.tools, "tenant_embedding_ids", [target["unit_id"]])
    # cos(30 degrees) ~= 0.26, well under the 0.40 floor.
    monkeypatch.setattr(api.tools.llm, "embed", lambda text: [0.26, 0.966])

    result = api.tools.search_poi(query, limit=5)
    assert result["results"] == []


def test_embed_disabled_is_a_silent_no_op(monkeypatch):
    """embeddings_enabled=False (the default outside explicit opt-in) must make
    _semantic_scores() return {} rather than raising or making a network call."""
    monkeypatch.setattr(api.tools.llm, "embeddings_enabled", False)
    assert api.tools._semantic_scores("anything") == {}


# --- Phase 2: LLM query-understanding fallback ---


def test_free_form_desire_query_is_search_intent_by_keywords_alone():
    """Baseline this upgrade fixes: 'I want to eat some sea food' matches no recommendation
    keyword, so classify_intent() alone lands on the generic 'search' fallback."""
    assert api.classify_intent(api.normalize_text("I want to eat some sea food")) == "search"


def test_free_form_desire_query_falls_back_to_search_when_llm_disabled():
    """With the understanding LLM off (the default in this test process — no
    MUKUJO_KIOSK_USE_OLLAMA), behavior is unchanged from before the upgrade: still 'search'.
    The upgrade is additive, never a dependency."""
    response = ask("I want to eat some sea food", language="en")
    assert response["intent"] == "search"


def test_understanding_fallback_reclassifies_free_form_desire_query(monkeypatch):
    """With the understanding LLM enabled and returning a usable rewrite, the free-form
    query becomes a 'recommendation' with the popup action and a grounded answer naming the
    context — the exact scenario from AI_CONCIERGE_UPGRADE_PLAN.md ('I want to eat some sea
    food' -> 'If you want seafood, I suggest ...')."""
    monkeypatch.setattr(api.tools.llm, "enabled", True)
    monkeypatch.setattr(
        api.tools.llm,
        "understand",
        lambda text, language: {
            "intent": "recommendation",
            "search_query": "seafood restaurant",
            "context_label": "seafood",
        },
    )
    fake_place = api.tools.public_place(api.tools.places_by_id[TENANTS[0]["unit_id"]])
    fake_search = {
        "tool": "search_poi",
        "status": "found",
        "query": "seafood restaurant",
        "category": None,
        "floor": None,
        "results": [{**fake_place, "score": 9.0}],
    }
    monkeypatch.setattr(api.tools, "search_poi", lambda *args, **kwargs: fake_search)

    response = ask("I want to eat some sea food", language="en", session_id="test-understand-1")
    assert response["intent"] == "recommendation"
    assert response["action"] == "show_units"
    assert response["places"]
    assert response["llm_used"] is False  # answer stays the deterministic template, not LLM-composed
    assert "seafood" in response["answer_text"].lower()


def test_understanding_failure_keeps_original_search_intent(monkeypatch):
    """If the LLM call fails/returns garbage (None), the fallback must be a no-op — same
    'search' intent as if understanding were never attempted."""
    monkeypatch.setattr(api.tools.llm, "enabled", True)
    monkeypatch.setattr(api.tools.llm, "understand", lambda text, language: None)
    response = ask("I want to eat some sea food", language="en")
    assert response["intent"] == "search"


def test_understanding_never_overrides_a_confident_keyword_intent(monkeypatch):
    """understand() must only fire when classify_intent() already fell through to 'search' —
    a normal route command must never take the (slower) LLM detour."""
    calls = []
    monkeypatch.setattr(api.tools.llm, "enabled", True)
    monkeypatch.setattr(
        api.tools.llm,
        "understand",
        lambda text, language: calls.append(text) or None,
    )
    tenant = TENANTS[0]
    response = ask(f"route to {tenant['display_name']}", language="en")
    assert response["intent"] == "route"
    assert calls == []


# --- Recommendation confidence gate (new: MIN_ASK_SCORE now applies here too) ---


def test_recommendation_low_confidence_falls_back_to_no_match(monkeypatch):
    """Recommendation results now get the same MIN_ASK_SCORE confidence gate as the plain
    search fallback — a weak/junk semantic-only match must not become a populated popup."""
    fake_place = api.tools.public_place(api.tools.places_by_id[TENANTS[0]["unit_id"]])
    fake_search = {
        "tool": "search_poi",
        "status": "found",
        "query": "x",
        "category": None,
        "floor": None,
        "results": [{**fake_place, "score": 0.5}],
    }
    monkeypatch.setattr(api.tools, "search_poi", lambda *args, **kwargs: fake_search)
    response = ask("แนะนำร้านอาหารหน่อย", session_id="test-low-confidence")
    assert response["intent"] == "recommendation"
    assert response["places"] == []
    assert response["action"] is None


def test_recommendation_still_locked_from_llm_rewrite_with_understanding(monkeypatch):
    """Extends the existing lock-answer-text regression guard (test_kiosk_api.py) to the
    understanding-driven path: even with a query rewrite, the sentence stays the
    deterministic template, never LLM-paraphrased."""
    monkeypatch.setattr(api.tools.llm, "enabled", True)
    monkeypatch.setattr(api.tools.llm, "chat", lambda system, messages: "MOCK LLM ANSWER")
    monkeypatch.setattr(
        api.tools.llm,
        "understand",
        lambda text, language: {
            "intent": "recommendation",
            "search_query": "seafood restaurant",
            "context_label": "seafood",
        },
    )
    fake_place = api.tools.public_place(api.tools.places_by_id[TENANTS[0]["unit_id"]])
    fake_search = {
        "tool": "search_poi",
        "status": "found",
        "query": "seafood restaurant",
        "category": None,
        "floor": None,
        "results": [{**fake_place, "score": 9.0}],
    }
    monkeypatch.setattr(api.tools, "search_poi", lambda *args, **kwargs: fake_search)

    response = ask("I want to eat some sea food", language="en", session_id="test-lock-understand")
    assert response["llm_used"] is False
    assert response["answer_text"] != "MOCK LLM ANSWER"
