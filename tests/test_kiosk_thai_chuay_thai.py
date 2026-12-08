"""Regression tests for the ไทยช่วยไทย co-payment intent.

Membership is a money fact: a visitor told the wrong shop walks there and is refused at the
till. Before this intent existed, "ร้านไหนมีไทยช่วยไทยบ้าง" tokenised down to the single word
"ไทย", retrieved Thai restaurants, and named a shop outside the scheme with exactly the
confidence of one inside it. These tests pin the two properties that failure violated: every
shop named as a member is one, and the answer is never a rephrasing.

Deterministic throughout — the LLM stays disabled, which is also the production behaviour here
(`lock_answer_text`).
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


def member_names():
    return {place["name"] for place in api.tools._thai_chuay_thai_places()}


def test_directory_has_members_to_test_against():
    """A green suite against an empty scheme would prove nothing."""
    assert member_names(), "no tenant carries thai_chuay_thai; these tests cannot detect a regression"


# --- the roster --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "question",
    [
        "ร้านไหนมีไทยช่วยไทยบ้าง",
        "ไทยช่วยไทยใช้ที่ไหนได้บ้าง",
        "ร้านไหนใช้สิทธิ์ได้บ้าง",
        "มีร้านไหนเข้าร่วมโครงการรัฐบ้าง",
        "ร้านไหนร่วมโครงการคนละครึ่งบ้าง",
    ],
)
def test_thai_phrasings_all_reach_the_scheme_intent(question):
    result = ask(question)
    assert result["intent"] == "thai_chuay_thai"
    assert result["action"] == "show_units"


@pytest.mark.parametrize(
    "question",
    ["Which shops accept Thai Chuay Thai?", "Which shops take part in the scheme?"],
)
def test_english_phrasings_reach_the_scheme_intent(question):
    result = ask(question, language="en")
    assert result["intent"] == "thai_chuay_thai"


def test_roster_names_every_member_and_nobody_else():
    """The original bug in one assertion: the answer named Mathilde Sweets, which is not in
    the scheme, alongside two shops that are."""
    result = ask("ร้านไหนมีไทยช่วยไทยบ้าง")
    members = member_names()
    assert {place["name"] for place in result["places"]} == members
    for name in members:
        assert name in result["answer_text"]
    outsiders = {place["name"] for place in api.tools.places} - members
    for name in outsiders:
        assert name not in result["answer_text"]


def test_roster_states_what_the_visitor_pays():
    result = ask("ร้านไหนมีไทยช่วยไทยบ้าง")
    share = round(api.THAI_CHUAY_THAI_VISITOR_SHARE * 100)
    assert f"{share}%" in result["answer_text"]


def test_answer_is_never_rephrased_by_the_model():
    """A shop list the model may rewrite is a shop list it may extend by one plausible name."""
    for question in ("ร้านไหนมีไทยช่วยไทยบ้าง", "ไทยช่วยไทยคืออะไร", "Thai Pepper ใช้ไทยช่วยไทยได้ไหม"):
        assert ask(question)["llm_used"] is False


# --- the scheme itself -------------------------------------------------------------------

@pytest.mark.parametrize("question", ["ไทยช่วยไทยคืออะไร", "ไทยช่วยไทยใช้ยังไง"])
def test_explanation_describes_the_scheme_not_the_roster(question):
    result = ask(question)
    assert result["intent"] == "thai_chuay_thai"
    share = round(api.THAI_CHUAY_THAI_VISITOR_SHARE * 100)
    assert f"{share}%" in result["answer_text"]
    assert str(len(member_names())) in result["answer_text"]


# --- one named shop ----------------------------------------------------------------------

def test_named_member_gets_a_yes_and_a_route():
    member = sorted(member_names())[0]
    result = ask(f"{member} ใช้ไทยช่วยไทยได้ไหม")
    assert result["intent"] == "thai_chuay_thai"
    assert [place["name"] for place in result["places"]] == [member]
    assert result["action"] == "show_route"


def test_named_non_member_gets_a_no_plus_the_alternatives():
    """A no is as much of an answer as a yes, and is useless without somewhere to go."""
    result = ask("Mathilde Sweets ใช้ไทยช่วยไทยได้ไหม")
    assert result["intent"] == "thai_chuay_thai"
    assert "Mathilde Sweets" in result["answer_text"]
    assert {place["name"] for place in result["places"]} == member_names()


def test_shop_named_in_english_is_recognised():
    """The words around the name ("accept", "subsidy") are not in any shop, which is the same
    signal an invented shop name gives — so eligibility keys off the name, not off rarity."""
    result = ask("Does Tori Sushi accept the government subsidy?", language="en")
    assert result["intent"] == "thai_chuay_thai"
    assert "Tori Sushi" in result["answer_text"]


def test_invented_shop_is_never_answered_as_a_real_one():
    """"Ghost Cafe" retrieves Columbus Cafe on the word "cafe". Answering "Columbus Cafe is
    not in the scheme" is a confident answer to a question nobody asked; the roster is."""
    result = ask("Does Ghost Cafe accept Thai Chuay Thai?", language="en")
    assert result["intent"] == "thai_chuay_thai"
    assert "Ghost Cafe" not in result["answer_text"]
    assert "Columbus Cafe" not in result["answer_text"]
    assert {place["name"] for place in result["places"]} == member_names()


def test_follow_up_uses_the_shop_from_the_previous_turn():
    session = "tct-followup"
    first = ask("ร้านซูชิอยู่ชั้นไหน", session_id=session)
    shop = first["places"][0]["name"]
    result = ask("ร้านนี้ใช้สิทธิ์ได้ไหม", session_id=session)
    assert result["intent"] == "thai_chuay_thai"
    assert shop in result["answer_text"]


# --- the intent must not steal from its neighbours ----------------------------------------

@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("ตอนนี้มีโปรโมชั่นอะไรบ้าง", "promotion"),
        ("ร้านซูชิอยู่ชั้นไหน", "route"),
        ("แนะนำร้านอาหารหน่อย", "recommendation"),
        ("ซูชิ ราคาเท่าไหร่", "product"),
        # A price question keeps its own intent even naming the scheme: the product answer
        # already speaks both numbers, and the visitor asked for one of them.
        ("ต้มยำกุ้งที่ Thai Pepper ใช้ไทยช่วยไทยราคาเท่าไหร่", "product"),
    ],
)
def test_neighbouring_intents_are_unchanged(question, expected):
    assert ask(question)["intent"] == expected


# --- the price a visitor actually hands over ----------------------------------------------

def test_scheme_price_survives_into_the_spoken_answer():
    """The card said 112 baht while the voice said 280. The voice is the half acted on at the
    till, so a product answer carrying a scheme price is not the model's to rewrite."""
    result = ask("ต้มยำกุ้งที่ Thai Pepper ราคาเท่าไหร่")
    assert result["intent"] == "product"
    assert result["llm_used"] is False
    card = result["detail_cards"][0]
    assert card["thai_chuay_thai"] is True
    scheme_price = card["price_thai_chuay_thai"].split()[0]
    assert scheme_price in result["answer_text"]
    assert card["price"].split()[0] in result["answer_text"]


def test_product_from_a_non_member_shop_shows_one_price_only():
    result = ask("ซูชิ ราคาเท่าไหร่")
    assert result["detail_cards"][0]["thai_chuay_thai"] is False
    assert result["detail_cards"][0]["price_thai_chuay_thai"] is None
