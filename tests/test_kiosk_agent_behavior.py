"""Regression tests for the agent-behavior optimization (see AGENT_OPTIMIZATION_PLAN.md).

Covers failure classes F1-F10 found in the 2026-07-05 scenario probe. All deterministic;
the LLM stays disabled so these pin the fallback layer's behavior.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from fastapi.testclient import TestClient

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api

client = TestClient(api.app)


def ask(text, language="th", session_id=None):
    body = {"text": text, "language": language}
    if session_id:
        body["session_id"] = session_id
    return client.post("/api/ask", json=body).json()


# --- F1/F2: conversational intents ---


@pytest.mark.parametrize(
    ("text", "lang", "intent"),
    [
        ("สวัสดีครับ", "th", "greeting"),
        ("hello", "en", "greeting"),
        ("ขอบคุณครับ", "th", "thanks"),
        ("thank you", "en", "thanks"),
        ("คุณทำอะไรได้บ้าง", "th", "capabilities"),
        ("what can you do?", "en", "capabilities"),
    ],
)
def test_conversational_intents_answer_canned(text, lang, intent):
    response = ask(text, language=lang)
    assert response["intent"] == intent
    assert response["answer_text"]
    assert response["places"] == []
    assert response["llm_used"] is False


def test_greeting_with_task_still_routes():
    response = ask("สวัสดีครับ พาไป Sephora")
    assert response["intent"] == "route"
    assert response["route"]["status"] == "ok"


# --- F3: venue-level info ---


@pytest.mark.parametrize(
    ("text", "lang", "must_contain"),
    [
        ("ห้างเปิดกี่โมง", "th", "10:00"),
        ("what time does the mall close?", "en", "22:00"),
        ("มีที่จอดรถไหม", "th", "จอดรถ"),
        ("is there wifi?", "en", "Wi-Fi"),
    ],
)
def test_venue_info_answers_about_the_mall(text, lang, must_contain):
    response = ask(text, language=lang)
    assert response["intent"] == "venue_info"
    assert must_contain in response["answer_text"]


def test_shop_hours_still_shop_level_not_venue():
    response = ask("Beauty Hall เปิดกี่โมง")
    assert response["intent"] == "tenant_info"
    assert response["places"][0]["name"] == "Beauty Hall"


# --- F4: report issue ---


def test_report_issue_points_to_customer_care():
    response = ask("ต้องการแจ้งปัญหา")
    assert response["intent"] == "report_issue"
    assert "Customer Care" in response["answer_text"]
    assert response["places"] and "Customer Care" in response["places"][0]["name"]


# --- F5: general promotions overview ---


def test_general_promotions_lists_shops_with_promotions():
    response = ask("มีโปรโมชันอะไรบ้าง")
    assert response["intent"] == "promotion"
    # show_detail, not show_units: the promo text is the answer, so the cards carry it
    # instead of the photo-only suggestion tray.
    assert response["action"] == "show_detail"
    assert len(response["places"]) == 3
    assert "โปรโมชั่น" in response["answer_text"]


def test_bare_promo_ask_always_shows_overview_even_mid_session():
    # A bare "any promotions?" must always pop the overview list, never silently reuse
    # whatever shop the visitor last looked at and jump straight to a route for it.
    session_id = "agent-behavior-promo-bare"
    first = ask("พาไป Beauty Hall", session_id=session_id)
    assert first["route"]["status"] == "ok"
    follow = ask("มีโปรโมชั่นอะไรบ้าง", session_id=session_id)
    assert follow["action"] == "show_detail"
    assert follow["route"] is None
    assert len(follow["places"]) == 3


def test_promo_follow_up_with_explicit_reference_uses_session_context():
    # "ร้านนี้มีโปรอะไรบ้าง" (this shop's promotion) is a genuine follow-up and should still
    # resolve against the last-viewed shop.
    session_id = "agent-behavior-promo-context"
    first = ask("พาไป Beauty Hall", session_id=session_id)
    assert first["route"]["status"] == "ok"
    follow = ask("ร้านนี้มีโปรโมชั่นอะไรบ้าง", session_id=session_id)
    assert follow["places"][0]["name"] == "Beauty Hall"


# --- F6: off-topic / low confidence ---


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("อากาศวันนี้เป็นยังไง", "th"),
        ("what's the weather today?", "en"),
        ("asdfghjkl", "en"),
    ],
)
def test_off_topic_rejected_politely_without_junk_places(text, lang):
    response = ask(text, language=lang)
    assert response["intent"] == "search"
    assert response["places"] == []
    # the polite no-match answer explains what the assistant CAN do
    assert ("ช่วยไม่ได้" in response["answer_text"]) or ("can't help" in response["answer_text"])


# --- F7: generic route ask prompts for a destination ---


def test_generic_route_ask_prompts_for_destination():
    response = ask("แนะนำเส้นทางไปร้านต่าง ๆ หน่อย")
    assert response["intent"] == "route"
    assert response["route"] is None
    assert response["places"]  # popular suggestions
    assert "ร้านไหน" in response["answer_text"]


# --- F8: where-is questions become routes ---


def test_where_is_shop_routes_to_it():
    response = ask("Beauty Hall อยู่ไหน")
    assert response["intent"] == "route"
    assert response["route"]["status"] == "ok"
    assert response["route"]["to"]["name"] == "Beauty Hall"


def test_where_is_restroom_routes_to_nearest():
    response = ask("ห้องน้ำอยู่ไหน")
    assert response["intent"] == "route"
    assert response["route"]["status"] == "ok"
    assert "Restroom" in response["route"]["to"]["name"]


# --- F9: hunger/food synonyms ---


def test_hungry_thai_recommends_food_places():
    response = ask("หิวข้าว มีร้านอะไรแนะนำ")
    assert response["intent"] == "recommendation"
    top_categories = {place["category"] for place in response["places"][:3]}
    assert top_categories <= {"restaurant", "fast_food", "cafe"}


def test_hungry_english_recommends_food_places():
    response = ask("I'm hungry", language="en")
    assert response["intent"] == "recommendation"
    assert response["places"]
    top_categories = {place["category"] for place in response["places"][:3]}
    assert top_categories <= {"restaurant", "fast_food", "cafe"}


# --- F10: empty input ---


def test_empty_input_prompts_examples():
    response = ask("")
    assert response["intent"] == "empty"
    assert response["places"] == []
    assert response["answer_text"]


# --- Bilingual routing (ASSISTANT_UPGRADE_PLAN.md Phase A) ---


@pytest.mark.parametrize(
    ("text", "fallback", "expected"),
    [
        ("ห้างเปิดกี่โมง", "en", "th"),  # Thai script always wins
        ("พาไป Sephora", "en", "th"),  # mixed script counts as Thai
        ("where is Sephora?", "th", "en"),  # English cue words switch to English
        ("take me to Beauty Hall", "th", "en"),
        ("Sephora", "th", "th"),  # bare name: keep the kiosk UI language
        ("Sephora", "en", "en"),
    ],
)
def test_detect_language(text, fallback, expected):
    assert api.detect_language(text, fallback=fallback) == expected


def test_english_question_answered_in_english_even_when_ui_is_thai():
    response = ask("what can you do?", language="th")
    assert response["language"] == "en"
    assert response["intent"] == "capabilities"
    assert not api.THAI_CHAR_RE.search(response["answer_text"])


def test_thai_question_answered_in_thai_even_when_ui_is_english():
    response = ask("ห้างเปิดกี่โมง", language="en")
    assert response["language"] == "th"
    assert "10:00" in response["answer_text"]


def test_llm_prompt_language_follows_question_not_ui(monkeypatch):
    captured = {}
    monkeypatch.setattr(api.tools.llm, "enabled", True)

    def fake_chat(system_prompt, messages):
        captured["system"] = system_prompt
        captured["user"] = messages[-1]["content"]
        return "MOCK LLM ANSWER"

    monkeypatch.setattr(api.tools.llm, "chat", fake_chat)
    response = ask("what time does Beauty Hall open?", language="th", session_id="bilingual-llm")
    assert response["language"] == "en"
    assert captured["system"].startswith("You are Mukujo")
    assert "in English" in captured["user"]



# --- Search relevance: a partial word match is not an answer ---


def test_unstocked_item_is_refused_not_answered_with_a_word_match():
    """"fresh lobster" used to return Fresh Cut Salon, a hair salon, because one common word
    out of two matched its name. Nothing in the venue sells lobster, and saying so is the
    only correct answer."""
    response = ask("where can I buy fresh lobster?", language="en")
    names = [place["name"] for place in response["places"]]
    assert "Fresh Cut Salon" not in names
    assert response["places"] == []


def test_unstocked_brand_is_refused_in_both_languages():
    for text, language in [("I want to buy a Rolex", "en"), ("ซื้อกุ้งมังกรได้ที่ไหน", "th")]:
        response = ask(text, language=language)
        assert response["places"] == [], f"{text} matched {response['places']}"


def test_named_item_still_wins_over_a_shop_that_matches_one_word():
    """The coverage rule must not cost real queries their answer: every top hit for "running
    shoes" has to match both words, not just "shoes"."""
    response = ask("where can I buy running shoes?", language="en")
    names = [place["name"] for place in response["places"][:3]]
    assert names
    for name in names:
        place = next(item for item in api.tools.places if item["name"] == name)
        assert "running" in place["search_text"]


def test_generic_words_are_not_treated_as_requirements():
    """"shop" is in a third of the directory: a sports shop must not be discarded for
    failing to contain the word "shop"."""
    assert api.tools._token_weight("shop") == 0.0
    assert api.tools._token_weight("pharmacy") > 0.0


def test_latin_containment_is_not_a_fuzzy_match():
    """"food" sits inside "seafood" by coincidence. Thai compounds nest for real, so
    containment stays loose there."""
    assert api.fuzzy_token_score("seafood", ["food"]) < 0.86
    assert api.fuzzy_token_score("sneakers", ["sneaker"]) >= 0.86
    assert api.fuzzy_token_score("รองเท้า", ["รองเท้าผ้าใบ"]) >= 0.86


# --- Alias bridge: answer under the name the visitor used ---


def test_promotion_for_an_alias_names_both_the_alias_and_the_shop():
    """A visitor who asks about Sephora and is told about Beauty Hall has been answered
    about a shop they never mentioned. The alias has to be spoken."""
    for text, language, shop in [
        ("Sephora มีโปรโมชั่นไหม", "th", "Beauty Hall"),
        ("Does Sephora have a promotion?", "en", "Beauty Hall"),
    ]:
        response = ask(text, language=language)
        assert response["intent"] == "promotion"
        assert [place["name"] for place in response["places"]] == [shop]
        assert "Sephora" in response["answer_text"]
        assert shop in response["answer_text"]


def test_alias_reaches_the_llm_payload():
    captured = {}
    import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as module

    place = module.tools.search_poi("Sephora", limit=1)["results"][0]
    captured["payload"] = module.llm_place_payload(place)
    assert place["matched_as"] == "Sephora"
    assert captured["payload"]["matched_as"] == "Sephora"


def test_category_alias_does_not_produce_a_bridge():
    """"ห้องน้ำ" is an alias of every restroom, so it is a category word used
    correctly — "restroom here is Restroom C" would explain nothing."""
    response = ask("ห้องน้ำอยู่ไหน", language="th")
    assert "Grand Quartier คือ" not in response["answer_text"]
    assert response["places"][0]["name"].startswith("Restroom")
    restroom = next(place for place in api.tools.places if place["name"] == response["places"][0]["name"])
    assert api.tools._matched_alias("ห้องน้ำ", restroom) is None


def test_proximity_words_do_not_outweigh_the_thing_being_asked_for():
    """"ใกล้ที่สุด" describes where the visitor is standing, not a place in the directory.
    Treated as a search term it outweighed "ห้องน้ำ" six to one and lost them the restroom."""
    response = ask("ห้องน้ำที่ใกล้ที่สุดอยู่ไหน", language="th")
    assert response["places"][0]["name"].startswith("Restroom")
    assert response["route"] is not None


def test_filler_words_cost_rank_but_never_the_answer():
    """A question always carries words no shop can contain, and no strip-list catches them
    all. The named shop must survive them."""
    response = ask("Beauty Hall ลดราคา 70% วันนี้ใช่ไหมครับ", language="th")
    assert [place["name"] for place in response["places"]] == ["Beauty Hall"]
    assert "70" not in response["answer_text"]


def test_navigation_verb_beats_a_topic_word_in_the_same_sentence():
    """"นำทางไปเทศกาลกินเจ" is a route request that happens to name a festival.

    Before this, `festival` was checked first and the visitor got the whole calendar read
    aloud with no mention of the navigation they asked for.
    """
    assert api.classify_intent(api.normalize_text("นำทางไปเทศกาลกินเจ")) == "route"
    assert api.classify_intent(api.normalize_text("พาไปเทศกาลลอยกระทง")) == "route"
    assert api.classify_intent(api.normalize_text("take me to the vegetarian festival")) == "route"
    # A question *about* the festival is still a festival question.
    assert api.classify_intent(api.normalize_text("เทศกาลกินเจจัดที่ไหน")) == "festival"
    assert api.classify_intent(api.normalize_text("มีเทศกาลอะไรบ้าง")) == "festival"


def test_routing_to_an_event_says_where_it_is_and_that_it_is_not_routable():
    """An event has no node on the map. Saying so beats walking the visitor to a shop that
    merely scored well on the words around the festival name."""
    response = ask("นำทางไปพื้นที่บริเวณ เทศการณ์กินเจได้มั้ยครับ")
    assert response["intent"] == "route"
    assert response["route"] is None
    assert response["action"] is None
    assert "กินเจ" in response["answer_text"]
    assert "โซนร้านอาหาร" in response["answer_text"]
    cards = response["detail_cards"]
    assert len(cards) == 1
    assert cards[0]["place_id"] is None, "a non-routable card must not look tappable"


def test_naming_one_festival_does_not_read_out_the_whole_calendar():
    response = ask("เทศกาลกินเจจัดที่ไหน")
    assert response["intent"] == "festival"
    assert len(response["detail_cards"]) == 1
    assert "ลอยกระทง" not in response["answer_text"]


def test_event_name_words_that_belong_to_other_answers_do_not_hijack_routing():
    """"อาหาร" sits inside "เทศกาลกินเจ อาหารมังสวิรัติ" — it must not turn a restaurant
    request into a festival announcement."""
    response = ask("นำทางไปร้านอาหาร")
    assert response["intent"] == "route"
    assert response["route"] is not None
    assert response["action"] == "show_route"


def test_visitor_facing_thai_spells_promotion_with_mai_ek():
    """โปรโมชั่น, not โปรโมชัน. The kiosk speaks this word aloud and prints it on the home
    screen, so a missing tone mark is visible to every visitor.

    The matcher lists keep both spellings on purpose — they exist to accept what a visitor
    types — so this checks what the kiosk *says*, not what it accepts.
    """
    import json

    webapp = ROOT / "webapp" / "kiosk-vue.js"
    text = webapp.read_text(encoding="utf-8")
    assert "โปรโมชัน" not in text.replace("โปรโมชั่น", ""), "kiosk-vue.js has an unaccented โปรโมชัน"

    response = ask("มีโปรโมชั่นอะไรบ้าง")
    for chip in response["followups"]:
        assert "โปรโมชัน" not in chip["label"].replace("โปรโมชั่น", "")

    # And the tolerant matcher must still accept the spelling visitors actually type.
    assert api.classify_intent(api.normalize_text("มีโปรโมชันอะไรบ้าง")) == "promotion"
