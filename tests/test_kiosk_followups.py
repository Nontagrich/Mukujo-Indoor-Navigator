"""Follow-up chip tests: every /api/ask answer carries tappable next-question chips."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from fastapi.testclient import TestClient

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api

client = TestClient(api.app)


def ask(text, language="th"):
    return client.post("/api/ask", json={"text": text, "language": language, "session_id": "fu-test"}).json()


def test_recommendation_chips_reference_top_place_thai():
    response = ask("แนะนำร้านอาหารหน่อย")
    chips = response["followups"]
    assert 1 <= len(chips) <= 3
    top_name = response["places"][0]["name"]
    assert top_name in chips[0]["label"]
    assert chips[0]["query"].startswith("พาไป")
    # Thai answer -> Thai chips
    assert any("โปรโมชั่น" in chip["label"] for chip in chips)


def test_recommendation_chips_english():
    response = ask("recommend a place to eat", language="en")
    chips = response["followups"]
    assert chips
    assert chips[0]["label"].startswith("Take me to")
    assert response["places"][0]["name"] in chips[0]["label"]


def test_route_chips_offer_hours_not_navigation():
    response = ask("พาไป Sephora")
    chips = response["followups"]
    assert chips
    assert "เปิดกี่โมง" in chips[0]["label"]


def test_greeting_gets_starter_chips():
    response = ask("สวัสดี")
    labels = [chip["label"] for chip in response["followups"]]
    assert "แนะนำร้านอาหาร" in labels
    assert "ห้องน้ำอยู่ไหน" in labels


def test_report_issue_and_thanks_have_no_chips():
    assert ask("ต้องการแจ้งปัญหา")["followups"] == []
    assert ask("ขอบคุณ")["followups"] == []


def test_chip_queries_are_answerable():
    """Tapping any chip must land on a sensible intent, not the search fallback."""
    response = ask("แนะนำร้านอาหารหน่อย")
    for chip in response["followups"]:
        follow = ask(chip["query"])
        assert follow["status"] == "ok"
        assert follow["answer_text"]
        assert follow["intent"] in ("route", "tenant_info", "promotion", "recommendation", "activity", "facility", "search")


def conversation(session_id):
    """Two turns sharing one session, so the second can refer back to the first's results."""
    def turn(text, language="th"):
        return client.post(
            "/api/ask", json={"text": text, "language": language, "session_id": session_id}
        ).json()

    return turn


def test_plural_followup_answers_about_the_shops_just_listed():
    """"ร้านพวกนี้มีโปรมั้ย" means the shops from the previous turn, not the mall's top three.

    The failure this locks down was silent: the plural phrasing missed a singular-only
    follow-up word list, so the question fell through to the mall-wide promotions overview
    and answered about three shops the visitor had never seen.
    """
    turn = conversation("plural-followup-test")
    first = turn("มีร้านอาหารไทยไหมครับแถวเนี้ย")
    listed = {place["id"] for place in first["places"]}
    assert len(listed) > 1, "this test needs a first turn that returns several shops"

    second = turn("แล้วร้านพวกนี้มีโปรโมชั่นอะไรมั้ยครับ")
    assert second["intent"] == "promotion"
    assert second["places"], "a plural follow-up must answer about something"
    assert {place["id"] for place in second["places"]} <= listed


def test_singular_followup_still_answers_about_one_shop():
    turn = conversation("singular-followup-test")
    turn("Sephora อยู่ไหน")
    response = turn("ร้านนี้มีโปรโมชั่นอะไรบ้าง")
    assert response["intent"] == "promotion"
    assert len(response["places"]) == 1


def test_bare_promotion_question_still_gets_the_mall_overview():
    """No back-reference, no session scoping: the general question keeps its general answer."""
    response = client.post("/api/ask", json={"text": "มีโปรโมชั่นอะไรบ้าง", "language": "th"}).json()
    assert response["intent"] == "promotion"
    assert response["places"]


def test_plural_followup_says_none_rather_than_changing_the_subject():
    """Shops with no promotion must produce "these have none", never unrelated shops."""
    turn = conversation("plural-empty-followup-test")
    first = turn("ห้องน้ำอยู่ไหน")
    listed = {place["id"] for place in first["places"]}
    second = turn("ร้านพวกนี้มีโปรมั้ย")
    assert second["intent"] == "promotion"
    assert {place["id"] for place in second["places"]} <= listed


def test_short_spoken_promotion_forms_are_recognised():
    """"มีโปร" / "จัดโปร" are how people actually say it out loud."""
    for text in ("ร้านพวกนี้มีโปรมั้ย", "ร้านพวกนี้จัดโปรอะไรบ้าง"):
        assert api.classify_intent(api.normalize_text(text)) == "promotion"


def test_shop_names_containing_pro_are_not_promotion_questions():
    """Thai intent words match as bare substrings, so "โปร" alone would hijack Pro Shopper."""
    assert api.classify_intent(api.normalize_text("Pro Shopper อยู่ไหน")) == "route"
    assert api.classify_intent(api.normalize_text("Promdee Fashion อยู่ชั้นไหน")) == "route"
