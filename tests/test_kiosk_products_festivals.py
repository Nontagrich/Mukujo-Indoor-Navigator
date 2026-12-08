"""Products, festivals, and per-shop promotions.

The load-bearing test here is test_every_product_belongs_to_its_shop_type: mock data is
only worth anything if a sports shop sells sports goods. The rest cover the query paths a
visitor actually uses to reach that data.
"""

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT / "scripts"))

from fastapi.testclient import TestClient

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api
from Routing_Map_Prototype.scripts.content_db import ContentDB
from Routing_Map_Prototype.scripts.migrate_from_json import migrate_festivals

client = TestClient(api.app)


def ask(text, language="th", session_id=None):
    body = {"text": text, "language": language}
    if session_id:
        body["session_id"] = session_id
    return client.post("/api/ask", json=body).json()


# ---- the mock data itself ----


def test_zone_is_gone_from_the_directory():
    """Zones were removed: no tenant carries one, and no answer can quote one."""
    for tenant in api.tools.mock_directory["tenants"]:
        assert "zone" not in tenant


def test_every_tenant_that_sells_things_has_products():
    """Only the service points (concierge, security, meeting point) may have none."""
    without = [t for t in api.tools.mock_directory["tenants"] if not t.get("products")]
    assert {t["subcategory_en"] for t in without} <= {
        "Concierge",
        "Customer care",
        "Meeting point",
        "Security service",
        "Shopping service",
    }
    assert len(without) == 5


def test_every_product_belongs_to_its_shop_type():
    """Products must fit the shop that sells them — a sports shop sells football boots, a
    jewelry shop does not. This is the whole point of keying the catalogue on subcategory,
    so it is asserted rather than eyeballed."""
    # (subcategory, words at least one product name must contain, words none may contain)
    expectations = [
        ("Sports shoes", {"football", "running", "basketball", "futsal", "socks"}, {"necklace", "perfume", "sushi"}),
        ("Sports gear", {"football", "badminton", "basketball", "knee", "bag"}, {"lipstick", "diaper", "ramen"}),
        ("Fragrance", {"parfum", "toilette", "fragrance", "lotion"}, {"boots", "necklace", "pizza"}),
        ("Skincare", {"serum", "sunscreen", "moisturiser", "cleansing", "mask"}, {"boots", "football", "sushi"}),
        ("Watches", {"watch", "wristwatch", "strap"}, {"football", "sunscreen", "nappies"}),
        ("Baby products", {"nappies", "bottle", "wipes", "stroller", "car seat"}, {"football", "perfume", "suit"}),
        ("Japanese restaurant", {"sushi", "ramen", "sashimi", "gyudon"}, {"boots", "necklace", "shampoo"}),
        ("Books and stationery", {"novel", "notebook", "pens", "book", "guide"}, {"football", "perfume", "nappies"}),
        ("Toys and kids", {"block", "teddy", "car", "puzzle", "painting"}, {"perfume", "sushi", "necklace"}),
        ("Eyewear", {"glasses", "sunglasses", "lenses", "contact"}, {"football", "sushi", "nappies"}),
    ]
    for subcategory, must_appear, must_not_appear in expectations:
        tenants = [t for t in api.tools.mock_directory["tenants"] if t["subcategory_en"] == subcategory]
        assert tenants, f"no tenant with subcategory {subcategory}"
        names = " ".join(p["name_en"].lower() for p in tenants[0]["products"])
        assert names, f"{subcategory} has no products"
        assert any(word in names for word in must_appear), f"{subcategory} products look wrong: {names}"
        for word in must_not_appear:
            assert word not in names, f"{subcategory} should not sell {word!r}: {names}"


def test_promotions_are_specific_to_the_shop_not_the_category():
    """The old data gave every shop in a category the same sentence. Two shops in the same
    broad category but different subcategories must now advertise different things."""
    by_sub = {}
    for tenant in api.tools.mock_directory["tenants"]:
        by_sub.setdefault(tenant["subcategory_en"], tenant)
    assert by_sub["Sports shoes"]["promotion_en"] != by_sub["Watches"]["promotion_en"]
    assert by_sub["Skincare"]["promotion_en"] != by_sub["Bags"]["promotion_en"]
    # And no promotion still carries the old placeholder wording.
    for tenant in api.tools.mock_directory["tenants"]:
        assert "Demo promotion" not in tenant["promotion_en"]


def test_products_are_searchable_as_shop_keywords():
    """A product name must make its shop findable through ordinary search, with no product
    intent involved — this is what keeps "football boots" working when phrased as a plain
    search rather than a question."""
    results = api.tools.search_poi("football boots")["results"]
    assert results
    assert results[0]["category"] == "sports"


# ---- product questions ----


def test_product_question_names_shop_and_price():
    response = ask("ขายรองเท้าฟุตบอลไหม")
    assert response["intent"] == "product"
    assert "Foot Locker" in response["answer_text"]
    assert "2,590" in response["answer_text"]


def test_product_question_english():
    response = ask("Do you sell football boots?", language="en")
    assert response["intent"] == "product"
    assert "Foot Locker" in response["answer_text"]
    assert "floor" in response["answer_text"].lower()


def test_product_question_shows_the_card_and_keeps_the_route():
    """A product answer shows its card rather than jumping to the 3D map — the price is what
    was asked for, and the map replaces it before it can be read. The route is still computed
    so the card's "take me there" button draws with no second request."""
    response = ask("ขายรองเท้าฟุตบอลไหม")
    assert response["action"] == "show_detail"
    assert response["route"] is not None


def test_plural_query_finds_singular_product():
    """"watches" must reach "Wristwatch" — a shopper never types the catalogue spelling."""
    found = api.tools.search_products("watches")
    assert found["status"] == "found"
    assert "watch" in found["results"][0]["name_en"].lower()


def test_rare_word_outranks_common_one():
    """"ผ้าอ้อมเด็ก" is nappies-for-kids. "เด็ก" (kids) is on dozens of products and
    "ผ้าอ้อม" (nappies) on one, so the rare word has to decide the winner."""
    found = api.tools.search_products("ผ้าอ้อมเด็ก")
    assert found["status"] == "found"
    assert "ผ้าอ้อม" in found["results"][0]["name_th"]


def test_english_token_does_not_match_mid_word():
    """"mat" must not match "Matcha Latte" — Latin tokens match on word boundaries."""
    found = api.tools.search_products("yoga mat")
    names = [item["name_en"].lower() for item in found["results"]]
    assert any("yoga mat" in name for name in names)
    assert not any("matcha" in name for name in names)


def test_gift_question_is_still_a_recommendation_not_a_product_lookup():
    """A person-and-occasion question wants shops, not a product called "gift"."""
    response = ask("ฉันอยากซื้อของขวัญให้ลูกสาว มีร้านไหนแนะนำไหม")
    assert response["intent"] == "recommendation"


def test_unknown_product_says_so_without_inventing_one():
    found = api.tools.search_products("submarine periscope")
    assert found["status"] == "not_found"
    assert found["results"] == []


def test_products_endpoint_lists_one_shop():
    tenant = next(t for t in api.tools.mock_directory["tenants"] if t["subcategory_en"] == "Sports shoes")
    payload = client.get("/api/products", params={"unit_id": tenant["unit_id"]}).json()
    assert payload["status"] == "ok"
    assert payload["results"]
    assert all(p["unit_id"] == tenant["unit_id"] for p in payload["results"])


def test_tenant_info_carries_the_shop_catalogue():
    tenant = next(t for t in api.tools.mock_directory["tenants"] if t["subcategory_en"] == "Watches")
    info = api.tools.get_tenant_info(tenant["unit_id"])
    assert info["status"] == "found"
    assert info["place"]["products"]


def test_price_zero_reads_as_on_request_not_free():
    """A gold valuation costs nothing to ask about but is not "0 baht"."""
    assert api.tools._format_price({"price_thb": 0}, "en") == "price on request"
    assert "บาท" not in api.tools._format_price({"price_thb": 0}, "th")
    assert api.tools._format_price({"price_thb": 2590}, "en") == "2,590 baht"


# ---- festivals ----


def test_festival_question_answers_with_a_festival():
    response = ask("มีเทศกาลอะไรบ้าง")
    assert response["intent"] == "festival"
    assert response["answer_text"]
    assert response["places"]


def test_festival_question_english():
    response = ask("What festivals are on?", language="en")
    assert response["intent"] == "festival"
    assert "Right now" in response["answer_text"] or "Coming up" in response["answer_text"]


def test_festivals_endpoint_separates_current_from_upcoming():
    payload = client.get("/api/festivals").json()
    assert payload["status"] == "ok"
    current = payload["current"]
    if current:
        assert current["id"] not in [event["id"] for event in payload["upcoming"]]


def test_festivals_are_never_all_in_the_past(tmp_path):
    """Festival windows are (month, day) pairs anchored at migration time; one that has
    already finished this year rolls to next year, so the demo is never an empty calendar."""
    db = ContentDB(tmp_path / "festivals.db")
    db.import_tenant({"unit_id": "unit_x", "display_name": "X"})
    migrate_festivals(db)
    upcoming = db.get_active_events(limit=20, event_type="festival")
    assert len(upcoming) == 8
    now = datetime.now().isoformat(timespec="seconds")
    assert all(event["ends_at"] >= now for event in upcoming)


def test_festival_window_crossing_new_year_does_not_invert(tmp_path):
    """The Christmas market runs 1 Dec - 5 Jan; its end must land in the following year."""
    db = ContentDB(tmp_path / "festivals_ny.db")
    migrate_festivals(db, today=datetime(2026, 6, 1))
    christmas = next(
        event
        for event in db.get_active_events(limit=20, event_type="festival")
        if "Christmas" in event["name_en"]
    )
    assert christmas["starts_at"] < christmas["ends_at"]
    assert christmas["starts_at"].startswith("2026-12")
    assert christmas["ends_at"].startswith("2027-01")


def test_activities_and_festivals_are_separable(tmp_path):
    db = ContentDB(tmp_path / "events_split.db")
    db.import_event(
        name_th="ก", name_en="An activity", where_th="ก", where_en="A",
        starts_at="2099-01-01T10:00:00", ends_at="2099-01-01T12:00:00",
    )
    migrate_festivals(db)
    festivals = db.get_active_events(limit=20, event_type="festival")
    activities = db.get_active_events(limit=20, event_type="activity")
    assert all(event["event_type"] == "festival" for event in festivals)
    assert [event["name_en"] for event in activities] == ["An activity"]
    # No filter returns both kinds.
    assert len(db.get_active_events(limit=50)) == len(festivals) + len(activities)


# ---- detail popup payload ----


def test_product_answer_carries_a_detail_card_with_the_price():
    """The price is what the visitor asked for; before this it existed only in the spoken
    sentence and never appeared on screen."""
    response = ask("ขายรองเท้าฟุตบอลไหม")
    assert response["action"] == "show_detail"
    card = response["detail_cards"][0]
    assert card["type"] == "product"
    assert "2,590" in card["price"]
    assert card["shop"] == "Foot Locker"
    assert card["floor"]


def test_product_card_keeps_the_route_ready():
    """Showing the card instead of the map must not cost the route — the card's button has
    to draw instantly, so the route stays in the same response."""
    response = ask("ขายรองเท้าฟุตบอลไหม")
    assert response["route"] is not None
    assert response["detail_cards"][0]["place_id"]


def test_festival_cards_mark_what_is_running_now():
    response = ask("มีเทศกาลอะไรบ้าง")
    assert response["action"] == "show_detail"
    cards = response["detail_cards"]
    assert cards
    assert all(card["type"] == "festival" for card in cards)
    assert all(card["when"] and card["where"] for card in cards)
    # A festival is not a directory entry, so it must never offer a route.
    assert all(card["place_id"] is None for card in cards)
    assert sum(1 for card in cards if card["status"] == "now") <= 1


def test_promotion_cards_carry_the_promo_text_and_a_route():
    response = ask("มีโปรโมชันอะไรบ้าง")
    assert response["action"] == "show_detail"
    cards = response["detail_cards"]
    assert cards
    for card in cards:
        assert card["type"] == "promotion"
        assert card["text"]
        assert card["place_id"]  # every promo shop is routable


def test_detail_cards_field_is_always_present():
    """The frontend tests one field instead of guarding on intent."""
    for question in ["ห้องน้ำอยู่ไหน", "สวัสดี", "Beauty Hall เปิดกี่โมง"]:
        assert "detail_cards" in ask(question)


def test_english_cards_are_in_english():
    response = ask("What festivals are on?", language="en")
    card = response["detail_cards"][0]
    assert card["title"].isascii()
    assert card["where"].isascii()


# --- ไทยช่วยไทย co-payment scheme -------------------------------------------------------


def test_exactly_three_shops_join_thai_chuay_thai():
    """The scheme is a scarce, visible thing in the demo, not a blanket discount."""
    joined = [t for t in api.tools.content.get_all_tenants_snapshot() if t.get("thai_chuay_thai")]
    assert len(joined) == 3
    # All food, because ไทยช่วยไทย exists to send trade to Thai-owned local businesses.
    assert all(t["category"] in ("restaurant", "fast_food", "cafe") for t in joined)


def test_participating_shop_quotes_the_reduced_price():
    api.tools.llm.enabled = False
    result = api.tools.answer_kiosk_question("ผัดไทยกุ้งสด ราคาเท่าไหร่", language="th", session_id="tct-1")
    card = result["detail_cards"][0]
    assert card["thai_chuay_thai"] is True
    # 40% of the 180 baht list price, and BOTH numbers reach the visitor: the amount to pay
    # and the amount saved.
    assert "72" in card["price_thai_chuay_thai"]
    assert "180" in card["price"]
    assert "72" in result["answer_text"] and "180" in result["answer_text"]
    assert "ไทยช่วยไทย" in result["answer_text"]


def test_shop_outside_the_scheme_is_untouched():
    api.tools.llm.enabled = False
    result = api.tools.answer_kiosk_question("ซูชิ ราคาเท่าไหร่", language="th", session_id="tct-2")
    card = result["detail_cards"][0]
    assert card["thai_chuay_thai"] is False
    assert card["price_thai_chuay_thai"] is None
    assert "ไทยช่วยไทย" not in result["answer_text"]


def test_discounted_price_is_in_the_payload_not_derived_by_the_model():
    """The model must never do the arithmetic — both numbers are handed to it."""
    api.tools.llm.enabled = False
    place = next(p for p in api.tools.places if p.get("name") == "Thai Pepper")
    payload = api.llm_place_payload(api.tools.get_tenant_info(place["id"])["place"])
    assert payload["thai_chuay_thai"] is True
    found = api.tools.search_products("ผัดไทยกุ้งสด", limit=1)["results"][0]
    assert api.tools._thai_chuay_thai_price(found) == 72


def test_price_on_request_stays_on_request_even_in_the_scheme():
    """A 0 price means "ask in store"; 40% of nothing is still nothing to quote."""
    api.tools.llm.enabled = False
    zero = {"price_thb": 0, "place": {"thai_chuay_thai": True}}
    assert api.tools._thai_chuay_thai_price(zero) is None
