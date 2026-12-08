#!/usr/bin/env python3
"""FastAPI kiosk service for the Grand Quartier routing prototype."""

from __future__ import annotations

import heapq
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

try:
    from .kiosk_llm import (
        SYSTEM_PROMPT_EN,
        SYSTEM_PROMPT_TH,
        OllamaClient,
        SessionStore,
        build_grounded_user_text,
        make_llm_client,
        resolve_ordinal_index,
    )
    from .kiosk_voice import F5TTSClient, KokoroTTS, WhisperSTT, make_stt_client
    from .kiosk_qr import generate_qr_png, mobile_route_url, public_base_url
    from .content_db import ContentDB
    from .migrate_from_json import seed_if_empty
except ImportError:
    from kiosk_llm import (
        SYSTEM_PROMPT_EN,
        SYSTEM_PROMPT_TH,
        OllamaClient,
        SessionStore,
        build_grounded_user_text,
        make_llm_client,
        resolve_ordinal_index,
    )
    from kiosk_voice import F5TTSClient, KokoroTTS, WhisperSTT, make_stt_client
    from kiosk_qr import generate_qr_png, mobile_route_url, public_base_url
    from content_db import ContentDB
    from migrate_from_json import seed_if_empty


ROOT = Path(__file__).resolve().parents[1]
WEBAPP_DIR = ROOT / "webapp"
DATA_PROCESSED = ROOT / "data_processed"
DATA_ROUTING = ROOT / "data_routing"
LANGUAGE_CONFIG_PATH = ROOT / "config" / "kiosk_language.json"
TENANT_EMBEDDINGS_PATH = DATA_PROCESSED / "tenant_embeddings.npy"
TENANT_EMBEDDINGS_IDS_PATH = DATA_PROCESSED / "tenant_embeddings_ids.json"

try:
    import numpy as np
except ImportError:
    np = None  # semantic search silently disables itself; see load_tenant_embeddings()

try:
    from pythainlp.tokenize import word_tokenize as thai_word_tokenize
except ImportError:
    thai_word_tokenize = None


class AskRequest(BaseModel):
    text: str
    language: str = "th"
    current_place_id: str | None = None
    session_id: str | None = None


class RouteRequest(BaseModel):
    from_id: str
    to_id: str
    language: str = "th"


def load_fc(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def clean_text(value: Any) -> str:
    return "" if value is None else str(value)


def normalize_text(text: str) -> str:
    lowered = text.lower().strip()
    decomposed = unicodedata.normalize("NFKD", lowered)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^0-9a-zก-๙'\s&-]+", " ", stripped)
    return re.sub(r"\s+", " ", cleaned).strip()


def compact_text(text: str) -> str:
    return re.sub(r"[^0-9a-zก-๙]+", "", normalize_text(text))


LANGUAGE_CONFIG = json.loads(LANGUAGE_CONFIG_PATH.read_text(encoding="utf-8"))
QUERY_SYNONYMS: dict[str, str] = LANGUAGE_CONFIG["query_synonyms"]
NAME_ALIASES: dict[str, list[str]] = LANGUAGE_CONFIG["name_aliases"]
CATEGORY_ALIASES: dict[str, list[str]] = LANGUAGE_CONFIG["category_aliases"]
CONNECTOR_ALIAS: str = LANGUAGE_CONFIG["connector_alias"]
INTENT_WORDS: dict[str, list[str]] = LANGUAGE_CONFIG["intent_words"]
ROUTE_DESTINATION_MARKERS: list[str] = LANGUAGE_CONFIG["route_destination_markers"]
# Verbs that ask for navigation and nothing else. Deliberately excludes "อยู่ไหน"/"where is",
# which are locational *questions* — "เทศกาลกินเจจัดที่ไหน" wants to know about the festival,
# while "นำทางไปเทศกาลกินเจ" wants to be walked there.
EXPLICIT_ROUTE_WORDS: list[str] = LANGUAGE_CONFIG["explicit_route_words"]
# Words inside event names that must never identify an event on their own. Two kinds: those
# every event name shares ("เทศกาล"), and those that belong to something else the kiosk
# answers — "อาหาร" sits inside "เทศกาลกินเจ อาหารมังสวิรัติ", so without it here
# "นำทางไปร้านอาหาร" would be answered with the vegetarian festival. Normalized, because
# that is what _event_named_in() compares against.
EVENT_GENERIC_NAME_WORDS: set[str] = {
    normalize_text(word)
    for word in (
        "เทศกาล", "มหกรรม", "ตลาด", "งาน", "อาหาร", "ลดราคา", "ราคา", "ร้าน", "โซน", "ชั้น",
        "festival", "market", "fair", "event", "sale", "food", "zone", "and", "the",
    )
}
# Distinctive enough to name an event by itself: "กินเจ", "ลอยกระทง", "สงกรานต์". Three Thai
# characters is short enough to collide with ordinary words ("ลอย" alone would).
EVENT_NAME_TOKEN_MIN_LEN = 4
FACILITY_CATEGORIES: list[dict[str, Any]] = LANGUAGE_CONFIG["facility_categories"]
# Plural forms are matched first and also count as contextual, so "ร้านพวกนี้" satisfies both
# checks; only the plural branch acts on all of the previous turn's results.
CONTEXTUAL_FOLLOWUP_PLURAL_WORDS: list[str] = LANGUAGE_CONFIG["contextual_followup"]["plural"]
CONTEXTUAL_FOLLOWUP_WORDS: list[str] = [
    *CONTEXTUAL_FOLLOWUP_PLURAL_WORDS,
    *LANGUAGE_CONFIG["contextual_followup"]["singular"],
]
INFO_QUERY_STRIP: list[str] = sorted(LANGUAGE_CONFIG["info_query_strip"], key=len, reverse=True)
# Longest-first, same as INFO_QUERY_STRIP: stripping "มี" before "มีขายไหม" would leave
# "ขายไหม" stuck to the product name.
PRODUCT_QUERY_STRIP: list[str] = sorted(LANGUAGE_CONFIG.get("product_query_strip", []), key=len, reverse=True)
STOPWORDS_NORM: set[str] = {
    normalize_text(word)
    for word in [*LANGUAGE_CONFIG["thai_stopwords"], *LANGUAGE_CONFIG.get("english_stopwords", [])]
}
VENUE_WORDS: list[str] = LANGUAGE_CONFIG.get("venue_words", [])
VENUE_TOPICS: dict[str, list[str]] = LANGUAGE_CONFIG.get("venue_topics", {})
VENUE_STANDALONE_TOPICS: set[str] = set(LANGUAGE_CONFIG.get("venue_standalone_topics", []))
CANNED_ANSWERS: dict[str, dict[str, str]] = LANGUAGE_CONFIG.get("canned_answers", {})
CATEGORY_LABELS: dict[str, dict[str, str]] = LANGUAGE_CONFIG.get("category_labels", {})

MIN_ASK_SCORE = 3.0

# "What is this scheme?" rather than "who is in it?" - the same intent, a different answer.
SCHEME_EXPLAIN_WORDS = (
    "คืออะไร", "แปลว่าอะไร", "หมายถึงอะไร", "ยังไง", "อย่างไร", "ใช้ยังไง", "ทำไง",
    "what is", "what's", "how does", "how do i use", "explain",
)

# Stripped before looking for a shop name, so the programme's own name cannot be mistaken for
# the shop being asked about.
SCHEME_QUERY_STRIP = (
    "ไทยช่วยไทย", "ไทยช่วยชาติ", "โครงการไทยช่วย", "โครงการ", "คนละครึ่ง",
    "ใช้สิทธิ์ได้ไหม", "ใช้สิทธิได้ไหม", "ใช้สิทธิ์", "ใช้สิทธิ", "ร่วมโครงการ", "เข้าร่วม",
    "thai chuay thai", "thaichuaythai", "thai helping thai", "thai help thai",
    "co-payment", "co payment", "government subsidy", "government scheme", "state subsidy",
)

# A price question keeps its own intent even when it mentions the co-payment scheme, because
# the product answer already speaks both the scheme price and the normal one.
PRICE_QUESTION_WORDS = (
    "ราคาเท่าไหร่", "ราคาเท่าไร", "กี่บาท", "เท่าไหร่", "เท่าไร",
    "how much", "what price", "the price of",
)

# Phrases that mean the answer is a refusal: the model was given a card, decided it did not
# actually answer the question, and said so. Retrieval still returned that card, so without a
# check the kiosk speaks "Ghost Cafe is not in our data" while highlighting Poem Cafe on the
# map - the visitor is told two contradictory things at once, and the map is the one they act
# on. Detecting a refusal from free text is inexact by nature, so the check only ever REMOVES
# a highlight; it can never add or alter a fact. See _drop_visuals_on_refusal().
REFUSAL_MARKERS_TH = (
    "ไม่มีข้อมูล",
    "ไม่พบข้อมูล",
    "ไม่ปรากฏ",
    "ไม่มีใน",
    "ยังไม่พบ",
    "ไม่ได้อยู่ในข้อมูล",
)
REFUSAL_MARKERS_EN = (
    "not listed",
    "not appear",
    "no information",
    "not available in",
    "not found in",
    "could not find",
    "couldn't find",
    "do not have information",
    "don't have information",
    "not in the",
)

# A token in more than this share of the directory ("shop", "gift", "shoes") describes the mall
# rather than the question, and carries no requirement weight in search_poi coverage.
GENERIC_TOKEN_DF_RATIO = 0.25

# Share of a place's keyword score that survives even when it matches none of the question.
# Coverage exists to rank partial answers below complete ones, not to veto them: a visitor's
# question always contains words no shop can contain ("ลดราคา 70% วันนี้ใช่ไหม"), and any
# fixed strip-list will always miss some. With an absolute veto, one unlisted filler word
# turns a named shop into "no match"; with a floor, it costs the shop rank and nothing else.
COVERAGE_FLOOR = 0.25

# ไทยช่วยไทย ("Thai helping Thai") — a คนละครึ่ง-style co-payment scheme. At a participating
# shop the visitor pays this share of the listed price and the scheme covers the rest. Kept as
# one constant because it is a policy number: when the programme changes, it changes here and
# nowhere else, and no stored price has to be rewritten.
THAI_CHUAY_THAI_VISITOR_SHARE = 0.40

# Semantic retrieval blending (AI_CONCIERGE_UPGRADE_PLAN.md Phase 1 / DATA_PLATFORM_PLAN.md
# Phase 1). Thresholds calibrated 2026-07-09 by probing bge-m3 cosine similarity on this
# tenant set: relevant queries land ~0.44-0.60 ("อยากได้รองเท้าวิ่ง" -> Runway Sneakers 0.603,
# "อยากกินซีฟู้ด" -> restaurants ~0.50), genuinely off-topic queries ("สอบถามเรื่องภาษี",
# "what is the weather like today") still land ~0.40-0.45 — bge-m3's cosine range is
# compressed, so 0.40 alone is not a safe floor. Scaling by SEMANTIC_WEIGHT so a borderline
# 0.40-0.45 match stays BELOW MIN_ASK_SCORE (must clear ~0.50 cosine to pass on semantic
# score alone) while a confident 0.55+ match passes even with zero keyword score.
SEMANTIC_MIN_COSINE = 0.40
SEMANTIC_WEIGHT = 6.0

# pgvector returns a top-K neighbour list rather than the full similarity column the numpy
# path produces. Anything outside K scores 0.0, which is what a sub-SEMANTIC_MIN_COSINE
# neighbour contributes anyway — 32 is far past where cosine drops under the 0.40 floor on
# this tenant set, so the two backends rank identically.
SEMANTIC_TOP_K = 32


def load_tenant_embeddings() -> tuple["np.ndarray | None", list[str]]:
    """Load the offline tenant embedding index built by scripts/build_embeddings.py.
    Returns (None, []) if numpy or the index files are unavailable — semantic search then
    silently no-ops and the deterministic keyword/fuzzy search is unaffected."""
    if np is None:
        return None, []
    if not TENANT_EMBEDDINGS_PATH.exists() or not TENANT_EMBEDDINGS_IDS_PATH.exists():
        return None, []
    try:
        matrix = np.load(TENANT_EMBEDDINGS_PATH)
        ids = json.loads(TENANT_EMBEDDINGS_IDS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None, []
    if matrix.shape[0] != len(ids):
        return None, []
    return matrix, ids


THAI_CHAR_RE = re.compile(r"[ก-๙]")

ENGLISH_CUE_WORDS: list[str] = LANGUAGE_CONFIG.get("language_detect", {}).get("english_cues", [])


def detect_language(text: str, fallback: str = "th") -> str:
    """Per-question answer language: Thai script always wins; English cue words switch to
    English; a bare name with no signal either way keeps the kiosk UI language."""
    if THAI_CHAR_RE.search(text):
        return "th"
    lowered = text.lower()
    if any(re.search(rf"\b{re.escape(cue)}\b", lowered) for cue in ENGLISH_CUE_WORDS):
        return "en"
    return "en" if fallback == "en" else "th"


def canned_answer(key: str, language: str) -> str:
    entry = CANNED_ANSWERS.get(key, {})
    return entry.get("en" if language == "en" else "th") or entry.get("th") or ""


def alias_bridge(place: dict[str, Any] | None, language: str) -> str:
    """Opening clause naming the shop the visitor's word actually refers to, or "" if they
    used the shop's own name. Answering a question about "Sephora" with a paragraph headed
    "Beauty Hall" is technically correct and reads like a non-sequitur."""
    alias = (place or {}).get("matched_as")
    if not alias:
        return ""
    return canned_answer("alias_bridge", language).format(alias=alias, name=place.get("name", ""))


def word_in_text(word: str, normalized: str) -> bool:
    """Substring match for Thai; word-boundary match for ASCII so 'hi' cannot fire inside 'which'."""
    word_norm = normalize_text(word)
    if not word_norm:
        return False
    if word_norm.isascii():
        return re.search(rf"(?<![0-9a-z]){re.escape(word_norm)}(?![0-9a-z])", normalized) is not None
    return word_norm in normalized


THAI_MONTH_ABBR = ["", "ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]


def format_event_when(starts_at: str, ends_at: str, language: str) -> str:
    """Real starts_at/ends_at (DATABASE_MIGRATION_PLAN.md) -> the same kind of short
    display string the old hardcoded "when_th"/"when_en" fields used to hold."""
    start = datetime.fromisoformat(starts_at)
    end = datetime.fromisoformat(ends_at)
    same_day = start.date() == end.date()
    if language == "en":
        if same_day:
            return f"{start.strftime('%a %d %b')} {start.strftime('%H:%M')}-{end.strftime('%H:%M')}"
        return f"{start.strftime('%d %b %H:%M')} - {end.strftime('%d %b %H:%M')}"
    start_th = f"{start.day} {THAI_MONTH_ABBR[start.month]}"
    if same_day:
        return f"{start_th} {start.strftime('%H:%M')}-{end.strftime('%H:%M')} น."
    end_th = f"{end.day} {THAI_MONTH_ABBR[end.month]}"
    return f"{start_th}-{end_th} {start.strftime('%H:%M')}-{end.strftime('%H:%M')} น."


def detect_venue_topic(normalized: str) -> str | None:
    has_venue_word = any(normalize_text(word) in normalized for word in VENUE_WORDS)
    for topic, words in VENUE_TOPICS.items():
        if any(word_in_text(word, normalized) for word in words):
            if topic in VENUE_STANDALONE_TOPICS or has_venue_word:
                return topic
    return None


def segment_thai_text(text: str) -> str:
    """Split Thai runs into dictionary words. Must run BEFORE normalize_text (which strips vowel marks)."""
    if thai_word_tokenize is None:
        return text
    parts: list[str] = []
    for chunk in text.split():
        if THAI_CHAR_RE.search(chunk):
            parts.extend(word for word in thai_word_tokenize(chunk, keep_whitespace=False) if word.strip())
        else:
            parts.append(chunk)
    return " ".join(parts)


def tokenize_query(text: str) -> list[str]:
    tokens = [token for token in normalize_text(segment_thai_text(text)).split(" ") if token]
    filtered = [token for token in tokens if token not in STOPWORDS_NORM]
    return filtered or tokens


def flatten_terms(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        terms: list[str] = []
        for child in value.values():
            terms.extend(flatten_terms(child))
        return terms
    if isinstance(value, list):
        terms: list[str] = []
        for child in value:
            terms.extend(flatten_terms(child))
        return terms
    return [str(value)]


def display_floor_label(level: Any) -> str:
    return "G" if str(level) == "0" else clean_text(level)


def is_toilet_unit(props: dict[str, Any]) -> bool:
    tags = props.get("original_tags") or {}
    values = {
        clean_text(props.get("amenity")),
        clean_text(props.get("room")),
        clean_text(tags.get("amenity")),
        clean_text(tags.get("room")),
    }
    return "toilets" in values or "toilet" in values


def restroom_facility_metadata(props: dict[str, Any], index: int) -> dict[str, Any]:
    suffix = chr(ord("A") + index - 1) if 1 <= index <= 26 else str(index)
    floor = display_floor_label(props.get("level") or "0")
    tags = props.get("original_tags") or {}
    facilities = ["restroom", "washroom", "toilet"]
    services_th = ["ห้องน้ำ"]
    services_en = ["restroom"]
    if clean_text(tags.get("wheelchair") or props.get("wheelchair")) == "yes":
        facilities.append("accessible")
        services_th.append("รองรับรถเข็น")
        services_en.append("wheelchair accessible")
    if clean_text(tags.get("changing_table") or props.get("changing_table")) == "yes":
        facilities.append("baby changing")
        services_th.append("โต๊ะเปลี่ยนผ้าเด็ก")
        services_en.append("baby changing table")
    if clean_text(tags.get("female") or props.get("female")) == "yes":
        facilities.append("female")
    if clean_text(tags.get("male") or props.get("male")) == "yes":
        facilities.append("male")
    if clean_text(tags.get("unisex") or props.get("unisex")) == "yes":
        facilities.append("unisex")
    name_en = f"Restroom {suffix}"
    name_th = f"ห้องน้ำ {suffix}"
    return {
        "display_name": name_en,
        "name_th": name_th,
        "name_en": name_en,
        "category": "toilets",
        "subcategory_th": "ห้องน้ำ",
        "subcategory_en": "Restroom",
        "floor": floor,
        "opening_hours": "10:00-22:00",
        "description_th": f"{name_th} เป็นห้องน้ำสำหรับผู้เข้าชมห้าง อยู่ชั้น {floor}",
        "description_en": f"{name_en} is a visitor restroom on floor {floor}.",
        "services": services_en,
        "tags": facilities,
        "aliases_th": ["ห้องน้ำ", "สุขา", "ห้องสุขา", "ล้างมือ", name_th],
        "aliases_en": ["toilet", "toilets", "restroom", "wc", "bathroom", "washroom", name_en],
        "search_keywords": ["ห้องน้ำ", "สุขา", "toilet", "restroom", "wc", "bathroom", *facilities],
        "image_note": "",
        "mock_source": "mukujo_demo_facility",
    }


def levenshtein_distance(left: str, right: str) -> int:
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, 1):
        current = [i]
        for j, right_char in enumerate(right, 1):
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            replace = previous[j - 1] + (left_char != right_char)
            current.append(min(insert, delete, replace))
        previous = current
    return previous[-1]


def similarity_ratio(left: str, right: str) -> float:
    left_key = compact_text(left)
    right_key = compact_text(right)
    if not left_key or not right_key:
        return 0.0
    distance = levenshtein_distance(left_key, right_key)
    return 1.0 - (distance / max(len(left_key), len(right_key)))


LATIN_RE = re.compile(r"[a-z]")

# A Latin containment only counts as a match if it is a prefix and the two words are close in
# length. Thai writes compounds without spaces, so "รองเท้า" nested inside "รองเท้าผ้าใบ" is a
# real match and containment must stay loose there. English gives no such licence: "food" sits
# inside "seafood" and "car" inside "carpet" by coincidence, and treating that as a 0.92 match
# is how a waffle shop became the venue's answer to "seafood restaurant".
LATIN_CONTAINMENT_MIN_RATIO = 0.7


def containment_matches(shorter: str, longer: str) -> bool:
    if shorter not in longer:
        return False
    if not (LATIN_RE.search(shorter) or LATIN_RE.search(longer)):
        return True
    return longer.startswith(shorter) and len(shorter) / len(longer) >= LATIN_CONTAINMENT_MIN_RATIO


def fuzzy_token_score(token: str, candidates: list[str]) -> float:
    token_key = compact_text(token)
    if len(token_key) < 4:
        return 0.0
    best = 0.0
    for candidate in candidates:
        candidate_key = compact_text(candidate)
        if len(candidate_key) < 4:
            continue
        pair = (token_key, candidate_key) if len(token_key) <= len(candidate_key) else (candidate_key, token_key)
        if containment_matches(*pair):
            best = max(best, 0.92)
        else:
            best = max(best, similarity_ratio(token_key, candidate_key))
    return best


def haversine_m(a: list[float], b: list[float]) -> float:
    lon1, lat1 = math.radians(a[0]), math.radians(a[1])
    lon2, lat2 = math.radians(b[0]), math.radians(b[1])
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371008.8 * 2 * math.asin(math.sqrt(h))


def path_bearing_deg(a: list[float], b: list[float]) -> float:
    lat = math.radians((a[1] + b[1]) / 2)
    dx = (b[0] - a[0]) * math.cos(lat)
    dy = b[1] - a[1]
    return math.degrees(math.atan2(dx, dy)) % 360


def flatten_route_points(line_groups: list[list[list[float]]], min_step_m: float = 2.0) -> list[list[float]]:
    """Join route edge coordinates into one polyline, dropping points closer than min_step_m."""
    points: list[list[float]] = []
    for group in line_groups:
        for coord in group:
            if not points or haversine_m(points[-1], coord) >= min_step_m:
                points.append(list(coord))
    return points


def detect_turns(points: list[list[float]], straight_threshold_deg: float = 30.0) -> list[dict[str, Any]]:
    """Return turn events along a polyline. delta > 0 means a right turn (bearings are clockwise)."""
    turns: list[dict[str, Any]] = []
    for index in range(1, len(points) - 1):
        bearing_in = path_bearing_deg(points[index - 1], points[index])
        bearing_out = path_bearing_deg(points[index], points[index + 1])
        delta = ((bearing_out - bearing_in + 540) % 360) - 180
        if abs(delta) >= straight_threshold_deg:
            turns.append({"index": index, "delta": delta})
    return turns


def path_distance_m(points: list[list[float]], start_index: int, end_index: int) -> float:
    return sum(haversine_m(points[i], points[i + 1]) for i in range(start_index, end_index))


def merge_turns(
    points: list[list[float]],
    turns: list[dict[str, Any]],
    *,
    merge_distance_m: float = 12.0,
    straight_threshold_deg: float = 30.0,
) -> list[dict[str, Any]]:
    """Collapse turns that are close together (doorway zigzags): net them out or keep one combined turn."""
    merged: list[dict[str, Any]] = []
    for turn in turns:
        if merged and path_distance_m(points, merged[-1]["index"], turn["index"]) < merge_distance_m:
            combined = ((merged[-1]["delta"] + turn["delta"] + 540) % 360) - 180
            merged[-1]["delta"] = combined
            merged[-1]["index"] = turn["index"]
            continue
        merged.append(dict(turn))
    return [turn for turn in merged if abs(turn["delta"]) >= straight_threshold_deg]


def turn_word(delta: float, language: str) -> str:
    side_th = "ขวา" if delta > 0 else "ซ้าย"
    side_en = "right" if delta > 0 else "left"
    magnitude = abs(delta)
    if magnitude >= 120:
        return f"เลี้ยวกลับทาง{side_th}" if language != "en" else f"make a sharp U-turn to the {side_en}"
    if magnitude < 55:
        return f"เลี้ยว{side_th}เล็กน้อย" if language != "en" else f"bear slightly {side_en}"
    return f"เลี้ยว{side_th}" if language != "en" else f"turn {side_en}"


def round_walk_distance(meters: float) -> int:
    return max(5, int(round(meters / 5.0)) * 5)


def feature_center(geometry: dict[str, Any] | None) -> list[float] | None:
    coords: list[list[float]] = []

    def collect(geom: dict[str, Any] | None) -> None:
        if not geom:
            return
        gtype = geom.get("type")
        values = geom.get("coordinates")
        if gtype == "Point":
            coords.append(values)
        elif gtype in {"LineString", "MultiPoint"}:
            coords.extend(values)
        elif gtype in {"Polygon", "MultiLineString"}:
            for part in values:
                coords.extend(part)
        elif gtype == "MultiPolygon":
            for polygon in values:
                for ring in polygon:
                    coords.extend(ring)
        elif gtype == "GeometryCollection":
            for child in geom.get("geometries", []):
                collect(child)

    collect(geometry)
    if not coords:
        return None
    return [
        sum(coord[0] for coord in coords) / len(coords),
        sum(coord[1] for coord in coords) / len(coords),
    ]


def _drop_visuals_on_refusal(result: dict[str, Any]) -> None:
    """When the spoken answer says the data does not cover the question, stop the screen from
    claiming otherwise.

    Retrieval is fuzzy on purpose, so "Ghost Cafe" reaches Poem Cafe and clears the confidence
    gate on category similarity alone. The composed answer then correctly refuses - and the
    kiosk highlights Poem Cafe anyway. Of the two, the visitor believes the map.

    A refusal is recognised by phrase, which cannot be exact. Two things keep the cost of a
    wrong guess to nothing worse than a missing highlight: the guard only clears `action`,
    `places`, `route` and `detail_cards` and never touches `answer_text`, and an answer that
    names the place it found is never treated as a refusal about that place ("Poem Cafe is on
    floor G, but I have no opening hours for it" keeps its route).
    """
    answer = (result.get("answer_text") or "").lower()
    if not answer:
        return
    markers = REFUSAL_MARKERS_EN if result.get("language") == "en" else REFUSAL_MARKERS_TH
    if not any(marker in answer for marker in markers):
        return
    places = result.get("places") or []
    if places and (places[0].get("name") or "").lower() in answer:
        return
    result["places"] = []
    result["route"] = None
    result["action"] = None
    result["detail_cards"] = []


class GrandQuartierKioskTools:
    def __init__(self, content: ContentDB | None = None) -> None:
        self.walkways = load_fc(DATA_PROCESSED / "walkways.geojson")
        self.corridors = load_fc(DATA_PROCESSED / "corridors.geojson")
        self.units = load_fc(DATA_PROCESSED / "units.geojson")
        self.pois = load_fc(DATA_PROCESSED / "pois.geojson")
        self.verticals = load_fc(DATA_PROCESSED / "vertical_connectors.geojson")
        self.nodes = load_fc(DATA_ROUTING / "routing_nodes.geojson")
        self.edges = load_fc(DATA_ROUTING / "routing_edges.geojson")
        # Content (tenants/promotions/events/venue FAQ) lives in SQLite now — see
        # DATABASE_MIGRATION_PLAN.md. self.mock_directory/self.mock_tenants_by_unit keep the
        # exact shape the rest of this class already expects; only their source changed.
        self.content = content or ContentDB()
        # The DB file is gitignored (mixes committed-worthy content with real visitor
        # sessions/analytics); a fresh clone has none, so self-seed from the still-tracked
        # JSON instead of silently booting with zero tenants.
        seed_if_empty(self.content)
        self.mock_directory: dict[str, Any] = {"tenants": self.content.get_all_tenants_snapshot()}
        self.mock_tenants_by_unit = {
            tenant["unit_id"]: tenant
            for tenant in self.mock_directory.get("tenants", [])
            if tenant.get("unit_id")
        }
        self._apply_mock_directory()

        self.nodes_by_id = {item["properties"]["id"]: item for item in self.nodes["features"]}
        self.edges_by_id = {item["properties"]["id"]: item for item in self.edges["features"]}
        self.places: list[dict[str, Any]] = []
        self.places_by_id: dict[str, dict[str, Any]] = {}
        self.adjacency: dict[str, list[dict[str, Any]]] = {}
        self._build_graph()
        self.main_route_node_ids = self._largest_route_component()
        self.default_start_id: str | None = None
        self._build_places()
        self.llm = make_llm_client()
        self.sessions = SessionStore(self.content)
        self.stt = make_stt_client()
        self.tts = F5TTSClient()
        self.tts_en = KokoroTTS()
        self.tenant_embeddings, self.tenant_embedding_ids = load_tenant_embeddings()
        # Lazily filled by _token_weight: how many places contain a given token. The place
        # index is static after startup, so a token's count never has to be recomputed.
        self._token_df_cache: dict[str, int] = {}
        self._alias_count_cache: dict[str, int] = {}
        # pgvector wins only when it actually holds vectors; an empty table means the
        # migration hasn't run yet, and silently scoring every tenant 0.0 would look like
        # "semantic search is broken" rather than "not loaded". Decided once at startup,
        # same as the .npy index above.
        self.use_pgvector = self.content.supports_vector and self.content.embedding_count() > 0

    def _apply_mock_directory(self) -> None:
        for feature in self.units["features"]:
            props = feature.get("properties", {})
            tenant = self.mock_tenants_by_unit.get(props.get("id"))
            if not tenant:
                continue
            props["original_grand_quartier_name"] = props.get("name")
            props["original_grand_quartier_category"] = props.get("category")
            props["name"] = tenant.get("display_name") or tenant.get("name_th") or tenant.get("name_en")
            props["category"] = tenant.get("category") or props.get("category")
            props["shop"] = tenant.get("subcategory_en") or tenant.get("category")
            props["is_searchable"] = True
            props["mock_tenant"] = tenant

    def _build_places(self) -> None:
        restroom_count = 0
        for feature in self.units["features"]:
            props = feature.get("properties", {})
            node_id = props.get("inside_node_id") or props.get("nearest_route_node_id")
            if is_toilet_unit(props):
                route_node_id = self._nearest_main_route_node(feature, node_id)
                if route_node_id not in self.nodes_by_id:
                    continue
                restroom_count += 1
                facility = restroom_facility_metadata(props, restroom_count)
                props["original_grand_quartier_name"] = props.get("name")
                props["name"] = facility["display_name"]
                props["category"] = facility["category"]
                props["shop"] = facility["subcategory_en"]
                props["is_searchable"] = True
                props["mock_facility"] = facility
                self._add_place(feature, "facility", route_node_id)
                continue
            if props.get("routing_excluded") or node_id not in self.nodes_by_id:
                continue
            self._add_place(feature, "unit", node_id)

        for feature in self.pois["features"]:
            props = feature.get("properties", {})
            node_id = props.get("nearest_node_id")
            if node_id not in self.nodes_by_id:
                continue
            self._add_place(feature, "poi", node_id)

        for feature in self.verticals["features"]:
            self._add_place(feature, "connector", None)

        preferred = [
            place
            for place in self.places
            if place["can_route"] and ("accueil" in place["search_text"] or "entrance" in place["search_text"])
        ]
        routed = [place for place in self.places if place["can_route"]]
        concierge = self.places_by_id.get("unit_107")
        if concierge and concierge["can_route"]:
            self.default_start_id = "unit_107"
        else:
            self.default_start_id = (preferred or routed)[0]["id"] if (preferred or routed) else None

    def _add_place(self, feature: dict[str, Any], kind: str, node_id: str | None) -> None:
        props = feature.get("properties", {})
        raw_name = clean_text(props.get("name") or props.get("id"))
        name = raw_name.replace("_", " ")
        original_name = clean_text(props.get("original_grand_quartier_name")).replace("_", " ")
        category = clean_text(props.get("category") or props.get("amenity") or props.get("type") or kind)
        mock_tenant = props.get("mock_tenant") or {}
        mock_facility = props.get("mock_facility") or {}
        place = {
            "id": props.get("id"),
            "name": name,
            "category": category,
            "kind": kind,
            "level": clean_text(props.get("level") or "0"),
            "node_id": node_id,
            "can_route": bool(node_id and node_id in self.nodes_by_id),
            "center": feature_center(feature.get("geometry")),
            "feature": feature,
            "mock_tenant": mock_tenant,
            "mock_facility": mock_facility,
        }
        blob = " ".join(
            [
                clean_text(place["id"]),
                place["name"],
                category,
                kind,
                clean_text(props.get("shop")),
                clean_text(props.get("amenity")),
                clean_text(props.get("type")),
                clean_text(mock_tenant.get("name_th")),
                clean_text(mock_tenant.get("name_en")),
                clean_text(mock_tenant.get("subcategory_th")),
                clean_text(mock_tenant.get("subcategory_en")),
                clean_text(mock_tenant.get("description_th")),
                clean_text(mock_tenant.get("description_en")),
                clean_text(mock_facility.get("name_th")),
                clean_text(mock_facility.get("name_en")),
                clean_text(mock_facility.get("subcategory_th")),
                clean_text(mock_facility.get("subcategory_en")),
                clean_text(mock_facility.get("description_th")),
                clean_text(mock_facility.get("description_en")),
            ]
        )
        aliases = place_aliases(place["name"], category, kind)
        if original_name:
            aliases.append(original_name)
            aliases.extend(place_aliases(original_name, category, kind))
        aliases.extend(flatten_terms(mock_tenant.get("aliases_th")))
        aliases.extend(flatten_terms(mock_tenant.get("aliases_en")))
        aliases.extend(flatten_terms(mock_tenant.get("search_keywords")))
        aliases.extend(flatten_terms(mock_tenant.get("services")))
        aliases.extend(flatten_terms(mock_tenant.get("tags")))
        aliases.extend(flatten_terms(mock_facility.get("aliases_th")))
        aliases.extend(flatten_terms(mock_facility.get("aliases_en")))
        aliases.extend(flatten_terms(mock_facility.get("search_keywords")))
        aliases.extend(flatten_terms(mock_facility.get("services")))
        aliases.extend(flatten_terms(mock_facility.get("tags")))
        place["exact_search_keys"] = [
            compact_text(term)
            for term in [
                place["name"],
                original_name,
                mock_tenant.get("display_name"),
                mock_tenant.get("name_th"),
                mock_tenant.get("name_en"),
                mock_facility.get("display_name"),
                mock_facility.get("name_th"),
                mock_facility.get("name_en"),
                *flatten_terms(mock_tenant.get("aliases_th")),
                *flatten_terms(mock_tenant.get("aliases_en")),
                *flatten_terms(mock_facility.get("aliases_th")),
                *flatten_terms(mock_facility.get("aliases_en")),
            ]
            if term and compact_text(term)
        ]
        place["search_text"] = normalize_text(" ".join([blob, *aliases]))
        place["search_terms"] = [token for token in place["search_text"].split(" ") if token]
        place["compact_search_text"] = compact_text(place["search_text"])
        self.places.append(place)
        self.places_by_id[place["id"]] = place

    def _build_graph(self) -> None:
        self.adjacency = {node_id: [] for node_id in self.nodes_by_id}
        for edge in self.edges["features"]:
            props = edge.get("properties", {})
            if not props.get("accessible", True):
                continue
            from_id = props.get("from")
            to_id = props.get("to")
            if from_id not in self.nodes_by_id or to_id not in self.nodes_by_id:
                continue
            cost = float(props.get("cost") or props.get("distance_m") or 1)
            edge_id = props.get("id")
            self.adjacency[from_id].append({"to": to_id, "cost": cost, "edge_id": edge_id})
            if props.get("bidirectional", True):
                self.adjacency[to_id].append({"to": from_id, "cost": cost, "edge_id": edge_id})

    def _largest_route_component(self) -> set[str]:
        visited: set[str] = set()
        largest: set[str] = set()
        for node_id in self.nodes_by_id:
            if node_id in visited:
                continue
            stack = [node_id]
            component: set[str] = set()
            visited.add(node_id)
            while stack:
                current = stack.pop()
                component.add(current)
                for edge in self.adjacency.get(current, []):
                    neighbor = edge["to"]
                    if neighbor not in visited:
                        visited.add(neighbor)
                        stack.append(neighbor)
            if len(component) > len(largest):
                largest = component
        return largest

    def _nearest_main_route_node(self, feature: dict[str, Any], fallback_node_id: str | None) -> str | None:
        if fallback_node_id in self.main_route_node_ids:
            return fallback_node_id
        center = feature_center(feature.get("geometry"))
        if not center:
            return fallback_node_id if fallback_node_id in self.nodes_by_id else None
        best_id: str | None = None
        best_distance = math.inf
        for node_id in self.main_route_node_ids:
            node = self.nodes_by_id.get(node_id)
            coord = (node or {}).get("geometry", {}).get("coordinates")
            if not coord:
                continue
            distance = haversine_m(center, coord)
            if distance < best_distance:
                best_distance = distance
                best_id = node_id
        return best_id or (fallback_node_id if fallback_node_id in self.nodes_by_id else None)

    def map_data(self) -> dict[str, Any]:
        return {
            "walkways": self.walkways,
            "corridors": self.corridors,
            "units": self.units,
            "pois": self.pois,
            "verticals": self.verticals,
            "nodes": self.nodes,
            "edges": self.edges,
            "places": [self.public_place(place) for place in self.places],
            "default_start_id": self.default_start_id,
        }

    def public_place(self, place: dict[str, Any]) -> dict[str, Any]:
        mock_facility = place.get("mock_facility") or {}
        result = {
            "id": place["id"],
            "name": place["name"],
            "category": place["category"],
            "kind": place["kind"],
            "level": (place.get("mock_tenant") or {}).get("floor") or mock_facility.get("floor") or place["level"],
            "node_id": place["node_id"],
            "can_route": place["can_route"],
            "center": place["center"],
        }
        mock_tenant = place.get("mock_tenant") or {}
        if mock_tenant:
            result.update(
                {
                    "name_th": mock_tenant.get("name_th"),
                    "name_en": mock_tenant.get("name_en"),
                    "subcategory_th": mock_tenant.get("subcategory_th"),
                    "subcategory_en": mock_tenant.get("subcategory_en"),
                    "description_th": mock_tenant.get("description_th"),
                    "description_en": mock_tenant.get("description_en"),
                    "opening_hours": mock_tenant.get("opening_hours"),
                    "services": mock_tenant.get("services", []),
                    "tags": mock_tenant.get("tags", []),
                    "images": mock_tenant.get("images", []),
                    "image_note": mock_tenant.get("image_note"),
                    "promotion_th": mock_tenant.get("promotion_th"),
                    "promotion_en": mock_tenant.get("promotion_en"),
                    "thai_chuay_thai": bool(mock_tenant.get("thai_chuay_thai")),
                    "mock_source": "mukujo_demo_directory",
                }
            )
        if mock_facility:
            result.update(
                {
                    "name_th": mock_facility.get("name_th"),
                    "name_en": mock_facility.get("name_en"),
                    "subcategory_th": mock_facility.get("subcategory_th"),
                    "subcategory_en": mock_facility.get("subcategory_en"),
                    "description_th": mock_facility.get("description_th"),
                    "description_en": mock_facility.get("description_en"),
                    "opening_hours": mock_facility.get("opening_hours"),
                    "services": mock_facility.get("services", []),
                    "tags": mock_facility.get("tags", []),
                    "images": [],
                    "image_note": mock_facility.get("image_note"),
                    "mock_source": mock_facility.get("mock_source", "mukujo_demo_facility"),
                }
            )
        return result

    def _semantic_scores(self, query: str) -> dict[str, float]:
        """Cosine similarity of `query` against the tenant embedding index, keyed by place id.

        Two interchangeable backends: pgvector when the content DB has vectors loaded,
        otherwise the offline .npy matrix. Both return plain cosine on the same scale, so
        SEMANTIC_MIN_COSINE / SEMANTIC_WEIGHT stay calibrated across the switch. Returns {}
        if neither index is available or embeddings are unreachable — callers must treat
        that as "no semantic signal," not an error.
        """
        if not query.strip():
            return {}
        if not self.use_pgvector and self.tenant_embeddings is None:
            return {}
        vector = self.llm.embed(query)
        if not vector:
            return {}
        if self.use_pgvector:
            return dict(self.content.search_similar_tenants(vector, limit=SEMANTIC_TOP_K))
        query_vector = np.asarray(vector, dtype=np.float32)
        norm = float(np.linalg.norm(query_vector))
        if norm == 0.0:
            return {}
        query_vector = query_vector / norm
        similarities = self.tenant_embeddings @ query_vector  # both unit-normalized -> cosine
        return {self.tenant_embedding_ids[i]: float(similarities[i]) for i in range(len(similarities))}

    def _token_weight(self, token: str) -> float:
        """How much of the question this token actually pins down. Same "rare words matter
        more" rule search_products already applies to the product catalogue, here over the
        place index: "pharmacy" appears in one place and "gift" in fifty-nine, so they must
        not count the same. A token no place contains at all gets the highest weight — the
        visitor named something the venue does not have, and that has to weigh against every
        partial match.

        Returns 0.0 for a token so common it carries no information ("shop", "gift"). Such a
        word is still worth score when it matches, but a place must never be discarded for
        failing to contain it — "sports shop" would otherwise demand the word "shop" from
        every sports shop in the directory.
        """
        total = len(self.places) or 1
        idf = math.log((total + 1) / (self._token_df(token) + 1)) + 1.0
        generic = math.log((total + 1) / (total * GENERIC_TOKEN_DF_RATIO + 1)) + 1.0
        return max(0.0, idf - generic)

    def names_absent_thing(self, query: str) -> bool:
        """Did the visitor name something no place in the directory contains at all?

        Retrieval is deliberately forgiving, so "Ghost Cafe" reaches Poem Cafe on the word
        "cafe" and clears MIN_ASK_SCORE at 4.8 - enough to draw a route to a shop the visitor
        never asked for. The distinguishing word is the tell: "ghost" appears in zero places,
        while every legitimate query measured here leaves none (a real name scores 22.6, and
        "ร้านซูชิอยู่ชั้นไหน" reduces to one token that one place does contain). The tokenizer
        has already dropped the question words, so what is left is what was actually named.

        Deliberately not fuzzy: this only reports that a typed word exists nowhere, which is
        a fact about the directory rather than a judgement about the visitor's intent.
        """
        # Only words the visitor typed AND the synonym map could not translate. "ลิฟต์" is in
        # zero places because the venue data names its elevators in English only - but the
        # synonym map already turned it into "elevator", which is in three. Counting an
        # already-translated word as absent refuses a question the search answers perfectly
        # well, which is the same rule the coverage weighting follows: an expansion may add
        # score, never a requirement.
        understood = understood_tokens(query)
        tokens = [t for t in dict.fromkeys(tokenize_query(query)) if t not in understood]
        return any(self._token_df(token) == 0 for token in tokens)

    def _token_df(self, token: str) -> int:
        if token not in self._token_df_cache:
            self._token_df_cache[token] = sum(1 for place in self.places if token in place["search_text"])
        return self._token_df_cache[token]

    def _matched_alias(self, query: str, place: dict[str, Any]) -> str | None:
        """The name the visitor used, when it is a registered alias rather than the shop's own
        name. Grand Quartier's Beauty Hall answers to "Sephora", and a visitor who typed
        Sephora and got a paragraph about Beauty Hall has been given the right shop under a
        name they never asked about. Carrying the alias lets the answer say so out loud —
        and, since exact_search_keys holds only names and aliases, a keyword hit like
        "coffee" never reaches here.

        Only aliases that pick out one place count. "ห้องน้ำ" is an alias of every restroom
        in the venue, so it is a category word the visitor used correctly, not another name
        for one shop — announcing "restroom here is Restroom C" explains nothing.
        """
        asked = compact_text(query)
        if not asked or asked not in place.get("exact_search_keys", []):
            return None
        if asked in compact_text(place["name"]):
            return None
        if asked not in self._alias_count_cache:
            self._alias_count_cache[asked] = sum(
                1 for other in self.places if asked in other.get("exact_search_keys", [])
            )
        if self._alias_count_cache[asked] != 1:
            return None
        # The visitor's own spelling, minus the punctuation their question left behind.
        display = re.sub(r"[^0-9A-Za-zก-๙'&.\- ]+", " ", query)
        return re.sub(r"\s+", " ", display).strip() or None

    def search_poi(
        self,
        query: str,
        *,
        category: str | None = None,
        floor: str | None = None,
        limit: int = 8,
    ) -> dict[str, Any]:
        expanded_query = expand_query(query, category)
        # Deduplicated: expand_query can append the same synonym from several keys, and
        # counting "restaurant" three times used to score a waffle shop above every actual
        # restaurant on a "seafood restaurant" query.
        tokens = list(dict.fromkeys(tokenize_query(expanded_query)))
        # Coverage is judged only on what the visitor actually typed, minus the words the
        # synonym map already understood. Expansion terms may add score but must never add a
        # *requirement* — otherwise a synonym the kiosk invented counts against the places it
        # was meant to help.
        understood = understood_tokens(query, category)
        asked_weights = {
            token: self._token_weight(token)
            for token in dict.fromkeys(tokenize_query(query))
            if token not in understood
        }
        asked_total = sum(asked_weights.values())
        category_norm = normalize_text(category or "")
        semantic_scores = self._semantic_scores(query)
        results: list[tuple[float, dict[str, Any]]] = []

        for place in self.places:
            if floor and place["level"] != floor:
                continue
            score = 0.0
            text = place["search_text"]
            compact_query = compact_text(expanded_query)
            raw_compact_query = compact_text(query)
            if not tokens:
                score = 1.0
            if raw_compact_query and raw_compact_query in place.get("exact_search_keys", []):
                score += 8.0
            if compact_query and len(compact_query) >= 4 and compact_query in place["compact_search_text"]:
                score += 5.0
            token_score = 0.0
            # How well each token was covered, not merely whether it was: an approximate hit
            # must not claim a term outright. "sports" is one edit away from "shorts", so a
            # jeans shop used to look like a complete answer to "where is the sports shop".
            credit: dict[str, float] = {}
            for token in tokens:
                if token in text:
                    token_score += 4.0 if token in normalize_text(place["name"]) else 2.0
                    credit[token] = 1.0
                else:
                    fuzzy = fuzzy_token_score(token, place["search_terms"])
                    if fuzzy >= 0.86:
                        token_score += 3.4
                        credit[token] = 0.85
                    elif fuzzy >= 0.76:
                        token_score += 1.8
                        credit[token] = 0.45
            # Scale the keyword score by the share of the question this place actually answers.
            # Without it, matching one word of "fresh lobster" scored the same as matching the
            # whole phrase, and a hair salon called Fresh Cut was the venue's answer to a
            # seafood question. Weighted by token specificity, so covering "lobster" counts for
            # far more than covering "fresh". Exact-name, category, and semantic bonuses stay
            # outside this: they are whole-query signals, not per-token ones.
            if asked_total > 0:
                covered = sum(weight * credit.get(token, 0.0) for token, weight in asked_weights.items())
                token_score *= COVERAGE_FLOOR + (1 - COVERAGE_FLOOR) * (covered / asked_total)
            score += token_score
            if category_norm and category_norm in text:
                score += 3.0
            # Semantic fallback: lets desire/category queries ("sea food", "อยากได้ของขวัญ")
            # surface tenants that share no keyword at all with the query. Exact/fuzzy name
            # hits above already dominate this (their bonuses are 1.3x-2x higher), so a real
            # name match is never displaced by a semantic neighbor.
            cosine = semantic_scores.get(place["id"], 0.0)
            if cosine >= SEMANTIC_MIN_COSINE:
                score += cosine * SEMANTIC_WEIGHT
            if score > 0 and place["can_route"]:
                score += 0.5
            if place["name"].lower().startswith("unnamed"):
                score -= 1.0
            if score > 0:
                results.append((score, place))

        results.sort(key=lambda item: (-item[0], item[1]["name"]))
        public_results = [
            self.public_place(place) | {"score": round(score, 2), "matched_as": self._matched_alias(query, place)}
            for score, place in results[:limit]
        ]
        return {
            "tool": "search_poi",
            "status": "found" if public_results else "not_found",
            "query": query,
            "category": category,
            "floor": floor,
            "results": public_results,
        }

    def get_route(self, from_id: str, to_id: str, *, language: str = "th") -> dict[str, Any]:
        start = self.places_by_id.get(from_id)
        dest = self.places_by_id.get(to_id)
        if not start or not dest:
            return {"tool": "get_route", "status": "not_found", "message": "Unknown start or destination."}
        if not start["can_route"] or not dest["can_route"]:
            return {
                "tool": "get_route",
                "status": "not_routable",
                "from": self.public_place(start),
                "to": self.public_place(dest),
                "message": "This place is searchable but not connected to the route graph yet.",
            }
        route = self._shortest_path(start["node_id"], dest["node_id"])
        if route is None:
            return {
                "tool": "get_route",
                "status": "no_path",
                "from": self.public_place(start),
                "to": self.public_place(dest),
            }
        route.update(
            {
                "tool": "get_route",
                "status": "ok",
                "from": self.public_place(start),
                "to": self.public_place(dest),
            }
        )
        route["description"] = self.describe_route(route, language=language)
        return route

    def _shortest_path(self, start_node: str, goal_node: str) -> dict[str, Any] | None:
        distances = {start_node: 0.0}
        previous: dict[str, tuple[str, str]] = {}
        queue: list[tuple[float, str]] = [(0.0, start_node)]
        visited: set[str] = set()

        while queue:
            distance, current = heapq.heappop(queue)
            if current in visited:
                continue
            visited.add(current)
            if current == goal_node:
                break
            for edge in self.adjacency.get(current, []):
                next_distance = distance + edge["cost"]
                if next_distance < distances.get(edge["to"], math.inf):
                    distances[edge["to"]] = next_distance
                    previous[edge["to"]] = (current, edge["edge_id"])
                    heapq.heappush(queue, (next_distance, edge["to"]))

        if goal_node not in distances:
            return None

        node_ids = [goal_node]
        edge_ids: list[str] = []
        cursor = goal_node
        while cursor != start_node:
            prev_node, edge_id = previous[cursor]
            node_ids.append(prev_node)
            edge_ids.append(edge_id)
            cursor = prev_node
        node_ids.reverse()
        edge_ids.reverse()

        line_groups = []
        for idx, edge_id in enumerate(edge_ids):
            edge = self.edges_by_id.get(edge_id)
            if not edge:
                continue
            coords = list(edge.get("geometry", {}).get("coordinates", []))
            if edge.get("properties", {}).get("from") != node_ids[idx]:
                coords.reverse()
            line_groups.append(coords)

        return {
            "nodes": node_ids,
            "edge_ids": edge_ids,
            "distance_m": round(distances[goal_node], 1),
            "line_groups": line_groups,
        }

    def nearest_landmark(self, point: list[float], *, exclude_ids: set[str], max_distance_m: float = 18.0) -> str | None:
        best_name: str | None = None
        best_distance = max_distance_m
        for place in self.places:
            if place["kind"] != "unit" or place["id"] in exclude_ids or not place["center"]:
                continue
            if place["name"].lower().startswith("unnamed"):
                continue
            distance = haversine_m(point, place["center"])
            if distance < best_distance:
                best_distance = distance
                best_name = place["name"]
        return best_name

    def turn_by_turn_steps(self, route: dict[str, Any], *, language: str = "th") -> list[str]:
        start = route.get("from", {}).get("name", "start")
        dest = route.get("to", {}).get("name", "destination")
        exclude_ids = {route.get("from", {}).get("id"), route.get("to", {}).get("id")}
        points = flatten_route_points(route.get("line_groups") or [])
        english = language == "en"

        steps = [f"Start at {start}." if english else f"เริ่มจาก {start}"]
        if len(points) < 2:
            distance = round_walk_distance(float(route.get("distance_m") or 0))
            steps.append(
                f"Follow the highlighted walkway for about {distance} meters."
                if english
                else f"เดินตามเส้นทางบนแผนที่ประมาณ {distance} เมตร"
            )
            steps.append(f"Arrive at {dest}." if english else f"ถึง {dest}")
            return steps

        turns = merge_turns(points, detect_turns(points))
        cursor = 0
        for turn in turns:
            leg_m = path_distance_m(points, cursor, turn["index"])
            if leg_m < 3:
                continue
            word = turn_word(turn["delta"], language)
            landmark = self.nearest_landmark(points[turn["index"]], exclude_ids=exclude_ids)
            walked = round_walk_distance(leg_m)
            if english:
                step = f"Walk straight for about {walked} meters, then {word}"
                step += f" at {landmark}." if landmark else "."
            else:
                step = f"เดินตรงไปประมาณ {walked} เมตร แล้ว{word}"
                step += f" ที่ {landmark}" if landmark else ""
            steps.append(step)
            cursor = turn["index"]

        final_m = path_distance_m(points, cursor, len(points) - 1)
        walked = round_walk_distance(final_m)
        steps.append(
            f"Walk about {walked} meters and arrive at {dest}."
            if english
            else f"เดินต่ออีกประมาณ {walked} เมตร ถึง {dest}"
        )
        return steps

    def describe_route(self, route: dict[str, Any], *, language: str = "th") -> dict[str, Any]:
        distance = float(route.get("distance_m") or 0)
        minutes = max(1, round(distance / 70))
        dest = route.get("to", {}).get("name", "destination")
        # Conversational, not a data readout: name the destination and roughly how long the
        # walk is, then point at the visual aids (map / QR) instead of narrating turns — the
        # turn-by-turn list still exists in `steps` for the on-screen "Steps" button.
        if language == "en":
            summary = f"Here's the route to {dest} — about a {minutes}-minute walk. Check the map above, or scan the QR code to take the directions with you."
        else:
            summary = f"นี่คือเส้นทางไปยัง {dest} ครับ ใช้เวลาเดินประมาณ {minutes} นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลย"
        steps = self.turn_by_turn_steps(route, language=language)
        return {"summary": summary, "steps": steps, "distance_m": distance, "estimated_minutes": minutes}

    def get_tenant_info(self, place_id: str) -> dict[str, Any]:
        place = self.places_by_id.get(place_id)
        if not place:
            return {"tool": "get_tenant_info", "status": "not_found", "place_id": place_id}
        public = self.public_place(place)
        # Products come from the DB rather than the place record so an admin editing a
        # price sees it in the next answer without regenerating the directory JSON.
        products = self.content.get_products_for_unit(place_id, limit=6)
        if products:
            public = public | {"products": products}
        return {"tool": "get_tenant_info", "status": "found", "place": public}

    def search_products(self, query: str, *, limit: int = 6) -> dict[str, Any]:
        """Which shop sells this thing. Each hit carries the shop so the answer can route.

        Token-scored, not a phrase match: a visitor says "watches" for a "Wristwatch" and
        "ผ้าอ้อมเด็ก" for "ผ้าอ้อมสำเร็จรูปแพ็คใหญ่". Tokenising with the same helper that
        powers shop search means Thai gets segmented properly instead of matched as one
        long string.
        """
        tokens = [token for token in tokenize_query(query) if token not in STOPWORDS_NORM]
        if not tokens:
            return {"tool": "search_products", "status": "not_found", "query": query, "results": []}

        candidates = []
        for product in self.content.all_products():
            place = self.places_by_id.get(product["unit_id"])
            if not place:
                continue  # a shop in the DB but not on the map: never offer a route to it
            # The shop's own category words join the product's: "ของเล่น" (toy) never appears
            # in "ตัวต่อเลโก้ชุดใหญ่" (a Lego set), but a Lego set in a toy shop is a toy, and
            # that is exactly how a visitor asks for one.
            tenant = place.get("mock_tenant") or {}
            haystack = normalize_text(
                " ".join(
                    [
                        product["name_th"],
                        product["name_en"],
                        *product.get("search_terms", []),
                        tenant.get("subcategory_th") or "",
                        tenant.get("subcategory_en") or "",
                    ]
                )
            )
            candidates.append((product, place, haystack))

        # Rare words matter more. "ผ้าอ้อมเด็ก" is two tokens, but "เด็ก" (kids) appears on
        # dozens of products while "ผ้าอ้อม" (nappies) appears on one — weighting both equally
        # let a kids t-shirt tie with the nappies the visitor actually asked for.
        total = len(candidates) or 1
        weights = {}
        for token in tokens:
            frequency = sum(1 for _, _, haystack in candidates if token_in_haystack(token, haystack))
            weights[token] = math.log((total + 1) / (frequency + 1)) + 1.0

        scored: list[tuple[float, dict[str, Any]]] = []
        for product, place, haystack in candidates:
            score = 0.0
            for token in tokens:
                weight = weights[token]
                if token_in_haystack(token, haystack):
                    score += weight
                elif token_in_haystack(singularize(token), haystack):
                    # "watches" -> "watch": the shopper's plural should still find the item.
                    score += weight * 0.8
                elif fuzzy_token_score(token, haystack.split(" ")) >= 0.86:
                    score += weight * 0.5
            if score <= 0:
                continue
            # Featured items break ties so a shop's headline product leads its own listing.
            score += 0.15 if product["featured"] else 0.0
            scored.append((score, product | {"place": self.public_place(place)}))

        scored.sort(key=lambda item: (-item[0], item[1]["price_thb"], item[1]["product_id"]))
        # Relevance floor relative to the best hit. Without it a two-word query like
        # "football boots" lists everything that matched only "boots" — hiking boots, a shoe
        # repair service — as if the shop stocked them alongside what was actually asked for.
        if scored:
            floor_score = scored[0][0] * PRODUCT_RESULT_FLOOR
            scored = [item for item in scored if item[0] >= floor_score]
        results = [product for _, product in scored[:limit]]
        return {
            "tool": "search_products",
            "status": "found" if results else "not_found",
            "query": query,
            "results": results,
        }

    def answer_kiosk_question(
        self,
        text: str,
        *,
        language: str = "th",
        current_place_id: str | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        language = detect_language(text, fallback=language)
        current_place_id = current_place_id or self.default_start_id
        normalized = normalize_text(text)
        if not compact_text(text):
            return {
                "intent": "empty",
                "answer_text": canned_answer("empty", language),
                "places": [],
                "route": None,
                "language": language,
                "action": None,
                "llm_used": False,
            }
        intent = classify_intent(normalized)
        # Query understanding (AI_CONCIERGE_UPGRADE_PLAN.md Phase 2): only fires when every
        # keyword rule missed — e.g. "I want to eat some sea food" matches no recommendation
        # keyword. Rewrites the query for search_poi() and may correct the intent; never runs
        # (and never overrides) an already-confident keyword classification.
        understanding = None
        if intent == "search" and self.llm.enabled:
            understanding = self.llm.understand(text, language)
            if understanding:
                intent = understanding["intent"]
        session = self.sessions.get(session_id)
        ordinal_place_id = None
        ordinal_index = resolve_ordinal_index(text)
        if ordinal_index is not None and ordinal_index < len(session["last_place_ids"]):
            ordinal_place_id = session["last_place_ids"][ordinal_index]

        result = self._answer_by_intent(
            intent,
            text,
            normalized,
            language=language,
            current_place_id=current_place_id,
            session=session,
            ordinal_place_id=ordinal_place_id,
            understanding=understanding,
        )
        result["language"] = language
        result.setdefault("action", None)
        # Always present so the frontend can test one field instead of guarding on intent.
        result.setdefault("detail_cards", [])
        result["llm_used"] = self._compose_llm_answer(result, text, language, session)
        _drop_visuals_on_refusal(result)
        self.sessions.update(
            session_id,
            user_text=text,
            answer_text=result["answer_text"],
            place_ids=[place["id"] for place in result["places"]],
        )
        return result

    def _answer_by_intent(
        self,
        intent: str,
        text: str,
        normalized: str,
        *,
        language: str,
        current_place_id: str | None,
        session: dict[str, Any],
        ordinal_place_id: str | None,
        understanding: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if intent in {"greeting", "thanks", "capabilities"}:
            return {"intent": intent, "answer_text": canned_answer(intent, language), "places": [], "route": None, "tool_payload": None}

        if intent == "report_issue":
            care = self.search_poi("customer care center information", limit=1)["results"]
            result = {"intent": intent, "answer_text": canned_answer("report_issue", language), "places": care, "route": None, "tool_payload": None}
            # The canned answer promises "เดี๋ยวผมแสดงตำแหน่งให้ครับ" — keep that promise:
            # draw the route to Customer Care Center just like promo/tenant answers do.
            self._attach_route_to_first_place(result, current_place_id, language)
            return result

        if intent == "venue_info":
            topic = detect_venue_topic(normalized) or "default"
            facts = self.content.get_venue_info(topic) or self.content.get_venue_info("default") or {}
            answer = facts.get("answer_en" if language == "en" else "answer_th") or canned_answer("no_match", language)
            return {"intent": intent, "answer_text": answer, "places": [], "route": None, "tool_payload": None}

        if intent == "festival":
            return self._answer_festivals(language, query=text)

        if intent == "activity":
            return self._answer_activities(language)

        if intent == "product":
            result = self._answer_product(strip_product_words(text), language)
            # Compute the route first, then show the card instead of the map. The price is
            # what the visitor asked for, and jumping straight to 3D wayfinding replaces it
            # with a map before they can read it. The route stays in the response, so the
            # card's "take me there" button draws instantly with no second request.
            self._attach_route_to_first_place(result, current_place_id, language)
            if result.get("detail_cards"):
                result["action"] = "show_detail"
            return result

        if intent == "thai_chuay_thai":
            return self._answer_thai_chuay_thai(
                text, normalized, language=language, current_place_id=current_place_id,
                session=session, ordinal_place_id=ordinal_place_id,
            )

        if intent == "promotion":
            result = self._answer_promotion(text, normalized, language=language, session=session, ordinal_place_id=ordinal_place_id)
            self._attach_route_to_first_place(result, current_place_id, language)
            return result

        if intent == "facility":
            category = facility_category(normalized)
            search = self.search_poi(text, category=category, limit=6)
            answer = self._format_search_answer(search, language)
            payload = {"intent": intent, "results": [llm_place_payload(item) for item in search["results"][:4]]}
            result = {"intent": intent, "answer_text": answer, "places": search["results"], "route": None, "tool_payload": payload}
            # "Where is the restroom?" should draw the way there, not just name it —
            # same promise-keeping as report_issue/tenant_info/promotion above.
            self._attach_route_to_first_place(result, current_place_id, language)
            return result

        if intent == "route":
            return self._answer_route(text, language=language, current_place_id=current_place_id, ordinal_place_id=ordinal_place_id)

        if intent == "tenant_info":
            result = self._answer_tenant_info(text, normalized, language=language, session=session, ordinal_place_id=ordinal_place_id)
            self._attach_route_to_first_place(result, current_place_id, language)
            return result

        if intent == "recommendation":
            # A query-understanding rewrite (e.g. "I want to eat some sea food" -> "seafood
            # restaurant") feeds retrieval; its context_label feeds the answer sentence. Both
            # are optional — keyword-matched recommendations (understanding is None) behave
            # exactly as before.
            query_text = (understanding or {}).get("search_query") or text
            search = self.search_poi(query_text, limit=5)
            confident_results = [item for item in search["results"] if item.get("score", 0) >= MIN_ASK_SCORE]
            if not confident_results:
                return {"intent": intent, "answer_text": canned_answer("no_match", language), "places": [], "route": None, "tool_payload": None}
            search = {**search, "results": confident_results}
            context = (understanding or {}).get("context_label") or recommendation_context_label(text, language)
            answer = self._format_recommendation_answer(search, language, context)
            payload = {
                "intent": intent,
                "recommendation_context": context,
                "answer_guidance": "Recommend the named places directly and include a short reason from subcategory/floor.",
                "results": [llm_place_payload(item) for item in search["results"][:4]],
            }
            return {
                "intent": intent,
                "answer_text": answer,
                "places": search["results"],
                "route": None,
                "tool_payload": payload,
                "lock_answer_text": True,
                # Suggestions send the visitor to the unit page to pick a shop themselves.
                "action": "show_units" if search["results"] else None,
            }

        query_text = (understanding or {}).get("search_query") or text
        search = self.search_poi(query_text, limit=6)
        confident = [item for item in search["results"] if item.get("score", 0) >= MIN_ASK_SCORE]
        if not confident:
            return {"intent": "search", "answer_text": canned_answer("no_match", language), "places": [], "route": None, "tool_payload": None}
        answer = self._format_search_answer({**search, "results": confident}, language)
        payload = {"intent": "search", "results": [llm_place_payload(item) for item in confident[:4]]}
        return {"intent": "search", "answer_text": answer, "places": confident, "route": None, "tool_payload": payload}

    def _answer_route(
        self,
        text: str,
        *,
        language: str,
        current_place_id: str | None,
        ordinal_place_id: str | None,
    ) -> dict[str, Any]:
        intent = "route"
        from_text, to_text = split_route_query(text)
        from_id = current_place_id
        if from_text:
            from_search = self.search_poi(from_text, limit=1)
            if from_search["results"]:
                from_id = from_search["results"][0]["id"]
        if ordinal_place_id:
            dest_results = [self.public_place(self.places_by_id[ordinal_place_id])]
        else:
            # An event named in the sentence settles the destination before any shop search
            # runs. Searching first let "นำทางไปเทศกาลกินเจ" match a food court on the words
            # around the festival name and route there confidently, never mentioning the
            # festival — the visitor is walked somewhere plausible for a reason that has
            # nothing to do with what they asked.
            named_event = self._event_named_in(text, language)
            if named_event:
                return self._answer_event_location(named_event, language)
            destination_query = to_text or text
            # A shop the venue does not have must not be answered with the nearest shop that
            # shares a word. Checked before the search so the refusal costs nothing.
            if self.names_absent_thing(destination_query):
                return {
                    "intent": intent,
                    "answer_text": canned_answer("no_match", language),
                    "places": [],
                    "route": None,
                    "tool_payload": None,
                }
            wants_facility = facility_category(normalize_text(destination_query)) is not None
            search_limit = 8 if wants_facility else 1
            dest_results = self.search_poi(destination_query, limit=search_limit)["results"]
            if wants_facility and from_id and dest_results:
                dest_results = self._nearest_route_results(from_id, dest_results) or dest_results[:1]
        if not dest_results or dest_results[0].get("score", MIN_ASK_SCORE) < MIN_ASK_SCORE:
            # Generic route ask ("แนะนำเส้นทางไปร้านต่าง ๆ") or unknown place: ask for a
            # destination and suggest popular routable places instead of guessing.
            popular = [self.public_place(place) for place in self.places if place["can_route"]][:4]
            return {"intent": intent, "answer_text": canned_answer("ask_destination", language), "places": popular, "route": None, "tool_payload": None}
        to_id = dest_results[0]["id"]
        route = self.get_route(from_id, to_id, language=language) if from_id else None
        if route and route.get("status") == "ok":
            answer = route["description"]["summary"]
        elif route and route.get("status") == "not_routable":
            answer = "พบสถานที่แล้ว แต่ยังไม่มีจุดเชื่อมกับเส้นทางเดินครับ" if language != "en" else "I found it, but it is not connected to the route graph yet."
        else:
            answer = "พบสถานที่แล้ว แต่ยังหาเส้นทางไม่ได้ครับ" if language != "en" else "I found it, but no route is available yet."
        answer = alias_bridge(dest_results[0], language) + answer
        payload = {
            "intent": intent,
            "destination": llm_place_payload(dest_results[0]),
            "route": llm_route_payload(route),
            "answer_guidance": (
                "Give one short, warm sentence naming the destination and roughly how long "
                "the walk is. Never list turn-by-turn directions — tell the visitor to check "
                "the map or scan the QR code for the full directions instead."
            ),
        }
        action = "show_route" if route and route.get("status") == "ok" else None
        return {"intent": intent, "answer_text": answer, "places": dest_results, "route": route, "tool_payload": payload, "action": action}

    def _event_named_in(self, text: str, language: str) -> dict[str, Any] | None:
        """The active event this text names, if any — matched on the distinctive part of its
        name, not the whole string.

        A visitor says "กินเจ", never "เทศกาลกินเจ อาหารมังสวิรัติ". Generic words are dropped
        so "เทศกาล" alone matches nothing: every festival contains it, so it identifies none
        of them.
        """
        normalized = normalize_text(text)
        if not normalized:
            return None
        best: tuple[int, dict[str, Any]] | None = None
        for event in self.content.get_active_events(limit=20):
            for key in ("name_th", "name_en"):
                name = event.get(key)
                if not name:
                    continue
                # Segment before splitting: Thai writes "เทศกาลกินเจ" as one run, so a
                # whitespace split hands back the whole compound and a visitor who said only
                # "กินเจ" matches nothing.
                for token in segment_thai_text(name).split():
                    token_norm = normalize_text(token)
                    if len(token_norm) < EVENT_NAME_TOKEN_MIN_LEN or token_norm in EVENT_GENERIC_NAME_WORDS:
                        continue
                    if token_norm in normalized and (best is None or len(token_norm) > best[0]):
                        best = (len(token_norm), event)
        return best[1] if best else None

    def _answer_event_location(self, event: dict[str, Any], language: str) -> dict[str, Any]:
        """Where an event is held, plus an honest statement that it has no route."""
        en = language == "en"
        name = event.get("name_en" if en else "name_th") or event.get("name_th")
        where = event.get("where_en" if en else "where_th") or event.get("where_th")
        when = format_event_when(event["starts_at"], event["ends_at"], language)
        if en:
            answer = (
                f"{name} is held at {where}, {when}. That event space is not a mapped "
                f"destination yet, so I cannot draw a walking route to it — but the area is "
                f"signposted once you are on that floor."
            )
        else:
            answer = (
                f"{name} จัดที่{where} {when} ครับ "
                f"พื้นที่จัดงานยังไม่ได้อยู่ในแผนที่เส้นทาง ผมจึงยังนำทางไปไม่ได้ "
                f"แต่มีป้ายบอกทางเมื่อขึ้นไปถึงชั้นนั้นแล้วครับ"
            )
        return {
            "intent": "route",
            "answer_text": answer,
            "places": [],
            "route": None,
            "tool_payload": None,
            "lock_answer_text": True,
            "action": None,
            "detail_cards": [
                {
                    "type": "festival" if event.get("event_type") == "festival" else "activity",
                    "place_id": None,  # still not routable — the card must not imply otherwise
                    "title": name,
                    "when": when,
                    "where": where,
                    "text": event.get("description_en" if en else "description_th"),
                    "status": "not_routable",
                }
            ],
        }

    def _nearest_route_results(self, from_id: str, places: list[dict[str, Any]]) -> list[dict[str, Any]]:
        scored: list[tuple[float, dict[str, Any]]] = []
        for place in places:
            if not place.get("can_route"):
                continue
            route = self.get_route(from_id, place["id"], language="en")
            if route.get("status") == "ok":
                scored.append((float(route.get("distance_m") or math.inf), place))
        scored.sort(key=lambda item: (item[0], item[1]["name"]))
        return [place for _, place in scored[:1]]

    def _answer_tenant_info(
        self,
        text: str,
        normalized: str,
        *,
        language: str,
        session: dict[str, Any],
        ordinal_place_id: str | None,
    ) -> dict[str, Any]:
        intent = "tenant_info"
        target = None
        matched_as = None
        if ordinal_place_id:
            target = self.places_by_id.get(ordinal_place_id)
        else:
            query = strip_info_words(text)
            if len(compact_text(query)) >= 3:
                search = self.search_poi(query, limit=1)
                if search["results"]:
                    target = self.places_by_id.get(search["results"][0]["id"])
                    matched_as = search["results"][0].get("matched_as")
            if not target and session["last_place_ids"]:
                target = self.places_by_id.get(session["last_place_ids"][0])
        if not target:
            asks_promo = any(word in normalized for word in ["โปรโมชั่น", "โปรโมชัน", "มีโปร", "ส่วนลด", "promotion", "discount"])
            if asks_promo:
                return self._answer_promotions_overview(language)
            answer = (
                "ยังไม่ทราบว่าหมายถึงร้านไหนครับ ลองพิมพ์ชื่อร้านอีกครั้งได้เลย"
                if language != "en"
                else "I am not sure which shop you mean. Please tell me the shop name."
            )
            return {"intent": intent, "answer_text": answer, "places": [], "route": None, "tool_payload": {"intent": intent, "results": []}}

        info = self.get_tenant_info(target["id"])
        public = info["place"] | ({"matched_as": matched_as} if matched_as else {})
        answer = alias_bridge(public, language) + self._format_tenant_answer(public, normalized, language)
        payload = {"intent": intent, "place": llm_place_payload(public)}
        return {"intent": intent, "answer_text": answer, "places": [public], "route": None, "tool_payload": payload}

    def get_directory(self, language: str = "th") -> dict[str, Any]:
        """Routable tenants grouped by category with localized labels, for the units screen."""
        groups: dict[str, list[dict[str, Any]]] = {}
        for tenant in self.mock_directory.get("tenants", []):
            place = self.places_by_id.get(tenant.get("unit_id"))
            if not place:
                continue
            public = self.public_place(place)
            if not public.get("can_route"):
                continue
            category = tenant.get("category") or "service"
            groups.setdefault(category, []).append(
                {
                    "id": public["id"],
                    "name": public["name"],
                    "level": public.get("level"),
                    "category": category,
                }
            )
        categories = []
        for key, units in groups.items():
            label_entry = CATEGORY_LABELS.get(key, {})
            units.sort(key=lambda unit: unit["name"] or "")
            categories.append(
                {
                    "key": key,
                    "label": label_entry.get("en" if language == "en" else "th") or key.replace("_", " ").title(),
                    "icon": label_entry.get("icon", "🏬"),
                    "count": len(units),
                    "units": units,
                }
            )
        categories.sort(key=lambda entry: (-entry["count"], entry["key"]))
        return {"categories": categories}

    def _attach_route_to_first_place(self, result: dict[str, Any], current_place_id: str | None, language: str) -> None:
        """Store detail/promo answers land on the route page: draw the way to the shop too."""
        if result.get("action") or result.get("route") is not None or not result.get("places") or not current_place_id:
            return
        first = result["places"][0]
        if not first.get("can_route") or first["id"] == current_place_id:
            return
        route = self.get_route(current_place_id, first["id"], language=language)
        if route.get("status") == "ok":
            result["route"] = route
            result["action"] = "show_route"

    def _shop_card(self, place: dict[str, Any], *, card_type: str, language: str, **extra: Any) -> dict[str, Any]:
        """One detail card pointing at a real shop.

        `place_id` is what lets the frontend offer "take me there"; it is only set when the
        shop is actually on the route graph, so the button never appears on something the
        kiosk cannot navigate to.
        """
        images = place.get("images") or []
        return {
            "type": card_type,
            "place_id": place["id"] if place.get("can_route") else None,
            "shop": place.get("name"),
            "floor": place.get("level"),
            "category": (place.get("subcategory_en") if language == "en" else place.get("subcategory_th"))
            or place.get("category"),
            "opening_hours": place.get("opening_hours"),
            "image": images[0] if images else None,
            **extra,
        }

    def _format_price(self, product: dict[str, Any], language: str) -> str:
        """0 THB means "quoted on request" (an eye test, a gold valuation), never "free"."""
        price = product.get("price_thb") or 0
        if not price:
            return "สอบถามราคาที่ร้าน" if language != "en" else "price on request"
        return f"{price:,.0f} baht" if language == "en" else f"{price:,.0f} บาท"

    def _thai_chuay_thai_price(self, product: dict[str, Any]) -> float | None:
        """What the visitor actually pays at a ไทยช่วยไทย shop, or None if not in the scheme.

        Computed here rather than stored, so the catalogue keeps exactly one price per item.
        A second stored price would drift the moment either number was edited, and the whole
        point of this architecture is that there is one source of truth per fact.
        """
        place = product.get("place") or {}
        price = product.get("price_thb") or 0
        if not price or not place.get("thai_chuay_thai"):
            return None
        return round(price * THAI_CHUAY_THAI_VISITOR_SHARE)

    def _price_phrase(self, product: dict[str, Any], language: str) -> str:
        """Price as spoken. At a participating shop, both numbers are said — the visitor needs
        the amount they will hand over, and the original is what makes the saving legible."""
        discounted = self._thai_chuay_thai_price(product)
        if discounted is None:
            return self._format_price(product, language)
        full = product.get("price_thb") or 0
        if language == "en":
            return f"{discounted:,.0f} baht with Thai Chuay Thai, down from {full:,.0f}"
        return f"{discounted:,.0f} บาท เมื่อใช้สิทธิ์ไทยช่วยไทย จากราคาปกติ {full:,.0f} บาท"

    def _answer_product(self, query: str, language: str) -> dict[str, Any]:
        """"Where can I buy football boots?" — names the product, the shop, and the price.

        The route is attached by the caller from the first place, same as every other
        answer that points at a shop, so a product question ends with directions.
        """
        found = self.search_products(query, limit=4)
        results = found["results"]
        if not results:
            answer = (
                f"ยังไม่พบสินค้าที่ตรงกับ {query} ในห้างครับ ลองบอกชื่อร้านหรือประเภทสินค้าได้เลยครับ"
                if language != "en"
                else f"I could not find a product matching {query} in the mall. Try a shop name or a product type."
            )
            return {
                "intent": "product",
                "answer_text": answer,
                "places": [],
                "route": None,
                "tool_payload": {"intent": "product", "results": []},
            }
        top = results[0]
        shop = top["place"]
        name = top["name_en" if language == "en" else "name_th"]
        price = self._price_phrase(top, language)
        # Deduplicated by name: several shops stock the same item, and listing it twice
        # reads like the kiosk is repeating itself rather than offering a second option.
        seen_names = {name}
        others = []
        for item in results[1:]:
            other = item["name_en" if language == "en" else "name_th"]
            if other in seen_names:
                continue
            seen_names.add(other)
            others.append(other)
            if len(others) == 2:
                break
        if language == "en":
            answer = f"{shop['name']} on floor {shop.get('level')} sells {name} at {price}."
            if others:
                answer += f" They also have {natural_join(others, 'and')}."
        else:
            answer = f"{shop['name']} ชั้น {shop.get('level')} มี{name} ราคา {price} ครับ"
            if others:
                answer += f" นอกจากนี้ยังมี {', '.join(others)} ด้วยครับ"
        payload = {
            "intent": "product",
            "query": query,
            "results": [
                {
                    "name_th": item["name_th"],
                    "name_en": item["name_en"],
                    "price_thb": item["price_thb"],
                    # Both numbers reach the model. The discounted price is the one a visitor
                    # acts on, and if it were computed only for display the model would have
                    # to derive it — which is exactly the arithmetic it must never invent.
                    "price_thb_thai_chuay_thai": self._thai_chuay_thai_price(item),
                    "thai_chuay_thai": bool((item["place"] or {}).get("thai_chuay_thai")),
                    "currency": item["currency"],
                    "shop": item["place"]["name"],
                    "floor": item["place"].get("level"),
                }
                for item in results
            ],
        }
        # Places carry the shops, deduplicated, so _attach_route_to_first_place routes to
        # the shop that stocks the top hit rather than to a product (which has no location).
        seen: set[str] = set()
        places = []
        for item in results:
            place = item["place"]
            if place["id"] in seen:
                continue
            seen.add(place["id"])
            places.append(place)
        # The price is the point of a product question, and it only ever existed in the
        # spoken sentence before this — a card puts it on screen where it can be read.
        cards = [
            self._shop_card(
                item["place"],
                card_type="product",
                language=language,
                title=item["name_en" if language == "en" else "name_th"],
                subtitle=item["name_th" if language == "en" else "name_en"],
                price=self._format_price(item, language),
                # The card carries the scheme price separately from the list price so the
                # frontend can show the saving rather than silently overwrite the number.
                price_thai_chuay_thai=(
                    f"{self._thai_chuay_thai_price(item):,.0f}"
                    + (" baht" if language == "en" else " บาท")
                    if self._thai_chuay_thai_price(item) is not None
                    else None
                ),
                thai_chuay_thai=bool((item["place"] or {}).get("thai_chuay_thai")),
            )
            for item in results
        ]
        return {
            "intent": "product",
            "answer_text": answer,
            "places": places,
            "route": None,
            "tool_payload": payload,
            "detail_cards": cards,
            # When the top item is in the co-payment scheme the sentence carries two prices,
            # and rephrasing dropped the one that matters: the model was handed "112 baht
            # with Thai Chuay Thai, down from 280" and said "280 baht". A price a visitor
            # hands over is not a sentence to be improved.
            "lock_answer_text": self._thai_chuay_thai_price(top) is not None,
        }

    def _answer_festivals(self, language: str, *, query: str = "") -> dict[str, Any]:
        """Mall festivals: what is running today first, then what is coming up.

        If the visitor named one, answer about that one. Reading the whole calendar back to
        someone who asked about กินเจ buries their answer in two festivals they did not ask
        about, and the kiosk speaks it aloud — the visitor has to listen to all of it.
        """
        en = language == "en"
        if query:
            named = self._event_named_in(query, language)
            if named and named.get("event_type") == "festival":
                return self._answer_event_location(named, language) | {"intent": "festival"}
        current = self.content.get_current_festival()
        upcoming = [
            event
            for event in self.content.get_active_events(limit=6, event_type="festival")
            if not current or event["id"] != current["id"]
        ][:3]
        if not current and not upcoming:
            answer = "ช่วงนี้ยังไม่มีข้อมูลเทศกาลครับ" if not en else "No festival information is available right now."
            return {"intent": "festival", "answer_text": answer, "places": [], "route": None, "tool_payload": None}

        def describe(event: dict[str, Any]) -> str:
            name = event.get("name_en" if en else "name_th") or event.get("name_th")
            where = event.get("where_en" if en else "where_th") or event.get("where_th")
            when = format_event_when(event["starts_at"], event["ends_at"], language)
            return f"{name} — {where}, {when}" if en else f"{name} ที่{where} {when}"

        parts = []
        if current:
            detail = current.get("description_en" if en else "description_th") or ""
            parts.append(
                f"Right now: {describe(current)}. {detail}" if en else f"ตอนนี้มี {describe(current)} {detail}"
            )
        if upcoming:
            joined = " / ".join(describe(event) for event in upcoming)
            parts.append(f"Coming up: {joined}." if en else f"เทศกาลถัดไป {joined}")
        cards = [
            {
                "id": f"festival_{event['id']}",
                "name": event.get("name_en" if en else "name_th") or event.get("name_th"),
                "kind": "activity",  # the frontend's non-routable card branch
                "category": "festival",
                "subcategory_en": format_event_when(event["starts_at"], event["ends_at"], language),
                "images": [],
                "can_route": False,
                "detail": describe(event),
            }
            for event in ([current] if current else []) + upcoming
        ]
        events = ([current] if current else []) + upcoming
        detail_cards = [
            {
                "type": "festival",
                "place_id": None,  # a festival is not a routable directory entry
                "title": event.get("name_en" if en else "name_th") or event.get("name_th"),
                "when": format_event_when(event["starts_at"], event["ends_at"], language),
                "where": event.get("where_en" if en else "where_th") or event.get("where_th"),
                "text": event.get("description_en" if en else "description_th"),
                "status": "now" if current and event["id"] == current["id"] else "upcoming",
            }
            for event in events
        ]
        return {
            "intent": "festival",
            "answer_text": " ".join(parts).strip(),
            "places": cards,
            "route": None,
            "tool_payload": None,
            "lock_answer_text": True,
            "action": "show_detail",
            "detail_cards": detail_cards,
        }

    def _answer_activities(self, language: str) -> dict[str, Any]:
        # Real dates now (DATABASE_MIGRATION_PLAN.md): events that already ended don't show
        # just because they're first in a list — a fresh query every time, not a static array.
        events = self.content.get_active_events(limit=4)
        if not events:
            answer = "ช่วงนี้ยังไม่มีข้อมูลกิจกรรมครับ" if language != "en" else "No event information is available right now."
            return {"intent": "activity", "answer_text": answer, "places": [], "route": None, "tool_payload": None}
        en = language == "en"
        lines = []
        cards = []
        for event in events:
            name = event.get("name_en" if en else "name_th") or event.get("name_th")
            where = event.get("where_en" if en else "where_th") or event.get("where_th")
            when = format_event_when(event["starts_at"], event["ends_at"], language)
            lines.append(f"{name} — {where}, {when}" if en else f"{name} ที่{where} {when}")
            # Events aren't routable places, so this card carries just enough for the
            # suggestion tray to render + speak it — not a real directory entry (see
            # can_route: False and the frontend's kind === "activity" branch).
            detail = f"{name} — {where}, {when}." if en else f"{name} จัดที่{where} {when} ครับ"
            cards.append(
                {
                    "id": f"activity_{event['id']}",
                    "name": name,
                    "kind": "activity",
                    "category": "activity",
                    "subcategory_en": when,
                    "images": [],
                    "can_route": False,
                    "detail": detail,
                }
            )
        intro = canned_answer("activity_intro", language)
        answer = f"{intro} {' / '.join(lines)}"
        detail_cards = [
            {
                "type": "activity",
                "place_id": None,  # an event is not a routable directory entry
                "title": event.get("name_en" if en else "name_th") or event.get("name_th"),
                "when": format_event_when(event["starts_at"], event["ends_at"], language),
                "where": event.get("where_en" if en else "where_th") or event.get("where_th"),
                "text": event.get("description_en" if en else "description_th"),
                "status": "festival" if event.get("event_type") == "festival" else "activity",
            }
            for event in events
        ]
        return {
            "intent": "activity",
            "answer_text": answer,
            "places": cards,
            "route": None,
            "tool_payload": None,
            "lock_answer_text": True,
            "action": "show_detail",
            "detail_cards": detail_cards,
        }

    def _thai_chuay_thai_places(self) -> list[dict[str, Any]]:
        """Every shop in the scheme, read off the column rather than searched for."""
        return [
            self.public_place(place)
            for place in self.places
            if (place.get("mock_tenant") or {}).get("thai_chuay_thai")
        ]

    def _place_named_in(self, query: str, place: dict[str, Any]) -> bool:
        """Did the visitor type this place's name, as opposed to a word it happens to share?

        "Is Tori Sushi in the scheme?" and "Is Ghost Cafe in the scheme?" both retrieve a real
        shop, and only the first one named it - the second reached Columbus Cafe on the word
        "cafe". Answering "Columbus Cafe is not in the scheme" to a question about Ghost Cafe
        is a confident answer to a question nobody asked.

        A key counts only when it picks out one place, which is what separates a name from a
        category word: "cafe" is a key of three shops, "torisushi" of one. The general
        score gate cannot make this call - a category match and a name match land two points
        apart, and the boundary moves with the directory.
        """
        compact = compact_text(query)
        if not compact:
            return False
        for key in place.get("exact_search_keys", []):
            if not key or key not in compact:
                continue
            if key not in self._alias_count_cache:
                self._alias_count_cache[key] = sum(
                    1 for other in self.places if key in other.get("exact_search_keys", [])
                )
            if self._alias_count_cache[key] == 1:
                return True
        return False

    def _answer_thai_chuay_thai(
        self,
        text: str,
        normalized: str,
        *,
        language: str,
        current_place_id: str | None,
        session: dict[str, Any],
        ordinal_place_id: str | None,
    ) -> dict[str, Any]:
        """Who is in the ไทยช่วยไทย scheme, what it is, and whether one named shop is in it.

        Membership is a money fact: a visitor who is told the wrong shop walks there and is
        refused at the till. So every answer here is built from the column and locked - the
        model never gets to rephrase a shop list it could extend by one plausible name.
        """
        share_percent = round(THAI_CHUAY_THAI_VISITOR_SHARE * 100)
        members = self._thai_chuay_thai_places()

        def scheme_rule() -> str:
            if language == "en":
                return f"At a participating shop you pay {share_percent}% of the listed price and the scheme covers the rest."
            return f"ที่ร้านที่ร่วมโครงการ จ่ายเพียง {share_percent}% ของราคาปกติ ส่วนที่เหลือโครงการช่วยออกให้ครับ"

        def member_labels() -> list[str]:
            return [
                f"{place['name']} (floor {place['level']})" if language == "en" else f"{place['name']} (ชั้น {place['level']})"
                for place in members
            ]

        if not members:
            answer = (
                "No shop is in the Thai Chuay Thai scheme at the moment."
                if language == "en"
                else "ตอนนี้ยังไม่มีร้านที่ร่วมโครงการไทยช่วยไทยครับ"
            )
            return {"intent": "thai_chuay_thai", "answer_text": answer, "places": [], "route": None,
                    "tool_payload": None, "lock_answer_text": True}

        # "What is it?" - the scheme itself, not the roster. Asked by a visitor who has seen
        # the logo somewhere and does not yet know whether it is worth asking about.
        if any(word_in_text(word, normalized) for word in SCHEME_EXPLAIN_WORDS):
            if language == "en":
                answer = f"Thai Chuay Thai is a co-payment scheme. {scheme_rule()} {len(members)} shops here take part."
            else:
                answer = f"ไทยช่วยไทยเป็นโครงการร่วมจ่ายครับ {scheme_rule()} ตอนนี้มี {len(members)} ร้านที่ร่วมโครงการ"
            return {"intent": "thai_chuay_thai", "answer_text": answer, "places": members,
                    "route": None, "tool_payload": None, "action": "show_units",
                    "lock_answer_text": True}

        # "Does this shop take it?" - a named shop, an ordinal ("ร้านที่สอง"), or the shop the
        # last turn was about. A no is as much of an answer as a yes and gets the same care.
        target = None
        if ordinal_place_id:
            target = self.places_by_id.get(ordinal_place_id)
        else:
            query = strip_info_words(strip_scheme_words(text))
            if len(compact_text(query)) >= 3:
                search = self.search_poi(query, limit=1)
                if search["results"]:
                    candidate = self.places_by_id.get(search["results"][0]["id"])
                    # Naming a shop is the bar, not scoring well. A near-miss falls through to
                    # the roster below, which answers the question either way.
                    if candidate and self._place_named_in(query, candidate):
                        target = candidate
            if not target and session["last_place_ids"] and is_contextual_followup(normalized):
                target = self.places_by_id.get(session["last_place_ids"][0])

        if target:
            public = self.public_place(target)
            if public.get("thai_chuay_thai"):
                if language == "en":
                    answer = f"Yes - {public['name']} is in the Thai Chuay Thai scheme. {scheme_rule()}"
                else:
                    answer = f"{public['name']} ร่วมโครงการไทยช่วยไทยครับ {scheme_rule()}"
                result = {"intent": "thai_chuay_thai", "answer_text": answer, "places": [public],
                          "route": None, "tool_payload": None, "lock_answer_text": True}
                # The visitor's next move is to go there, so draw the route with the answer.
                self._attach_route_to_first_place(result, current_place_id, language)
                return result
            joined = natural_join(member_labels(), "and" if language == "en" else "และ")
            if language == "en":
                answer = f"{public['name']} is not in the Thai Chuay Thai scheme. The shops that are: {joined}."
            else:
                answer = f"{public['name']} ยังไม่ได้ร่วมโครงการไทยช่วยไทยครับ ร้านที่ร่วมตอนนี้คือ {joined}"
            return {"intent": "thai_chuay_thai", "answer_text": answer, "places": members,
                    "route": None, "tool_payload": None, "action": "show_units",
                    "lock_answer_text": True}

        # Default: the roster.
        joined = natural_join(member_labels(), "and" if language == "en" else "และ")
        if language == "en":
            answer = f"{len(members)} shops take part in Thai Chuay Thai: {joined}. {scheme_rule()}"
        else:
            answer = f"ตอนนี้มีร้านที่ร่วมโครงการไทยช่วยไทย {len(members)} ร้านครับ {joined} {scheme_rule()}"
        return {"intent": "thai_chuay_thai", "answer_text": answer, "places": members,
                "route": None, "tool_payload": None, "action": "show_units",
                "lock_answer_text": True}

    def _answer_promotion(
        self,
        text: str,
        normalized: str,
        *,
        language: str,
        session: dict[str, Any],
        ordinal_place_id: str | None,
    ) -> dict[str, Any]:
        """Visitor intent #5: a specific shop's promotion if one is named (or in session
        context), otherwise the mall-wide promotions overview."""
        target = None
        matched_as = None
        if ordinal_place_id:
            target = self.places_by_id.get(ordinal_place_id)
        else:
            query = strip_info_words(text)
            if len(compact_text(query)) >= 3:
                search = self.search_poi(query, limit=1)
                if search["results"] and search["results"][0].get("score", 0) >= MIN_ASK_SCORE:
                    target = self.places_by_id.get(search["results"][0]["id"])
                    matched_as = search["results"][0].get("matched_as")
            if not target and session["last_place_ids"] and is_contextual_followup(normalized):
                if is_plural_followup(normalized):
                    return self._answer_promotions_for(session["last_place_ids"], language)
                target = self.places_by_id.get(session["last_place_ids"][0])
        if not target:
            return self._answer_promotions_overview(language)
        info = self.get_tenant_info(target["id"])
        public = info["place"] | ({"matched_as": matched_as} if matched_as else {})
        answer = alias_bridge(public, language) + self._format_tenant_answer(public, normalized, language)
        payload = {"intent": "promotion", "place": llm_place_payload(public)}
        promo_row = self.content.get_promotion_for_unit(public["id"])
        cards = []
        if promo_row:
            text = (promo_row.get("text_en") if language == "en" else promo_row.get("text_th")) or promo_row.get("text_th")
            cards = [
                self._shop_card(
                    public, card_type="promotion", language=language, title=public.get("name"), text=text
                )
            ]
        return {
            "intent": "promotion",
            "answer_text": answer,
            "places": [public],
            "route": None,
            "tool_payload": payload,
            "detail_cards": cards,
        }

    def _answer_promotions_for(self, place_ids: list[str], language: str) -> dict[str, Any]:
        """Promotions across the shops the previous turn named — "ร้านพวกนี้มีโปรอะไรมั้ย".

        Scoped deliberately to `place_ids` and never widened. Falling back to the mall-wide
        overview when none of these shops has a promotion would answer a question the visitor
        did not ask, with shops they were not looking at; "these five have none" is the true
        answer and the useful one. Order follows the previous turn's ranking so the shop the
        visitor is most likely picturing is named first.
        """
        places = [self.places_by_id[pid] for pid in place_ids if pid in self.places_by_id]
        text_key = "text_en" if language == "en" else "text_th"
        found: list[tuple[dict[str, Any], str]] = []
        for place in places:
            promo = self.content.get_promotion_for_unit(place["id"])
            if not promo:
                continue
            text = promo.get(text_key) or promo.get("text_th") or promo.get("text_en")
            if text:
                found.append((self.public_place(place), text))

        if not found:
            named = natural_join([place["name"] for place in places[:3]], "และ" if language != "en" else "and")
            answer = (
                f"ตอนนี้ {named} ยังไม่มีโปรโมชั่นครับ"
                if language != "en"
                else f"{named} have no promotions running right now."
            )
            return {
                "intent": "promotion",
                "answer_text": answer,
                "places": [self.public_place(place) for place in places],
                "route": None,
                "tool_payload": None,
                "lock_answer_text": True,
                "action": "show_units",
                "detail_cards": [],
            }

        joined = " / ".join(f"{place['name']}: {text}" for place, text in found)
        if language == "en":
            answer = f"Among those shops: {joined}. Tap one below for directions."
        else:
            answer = f"ในกลุ่มร้านที่แนะนำไป มีโปรโมชั่นดังนี้ครับ {joined} กดที่ร้านด้านล่างเพื่อดูเส้นทางได้เลยครับ"
        cards = [
            self._shop_card(place, card_type="promotion", language=language, title=place.get("name"), text=text)
            for place, text in found
        ]
        return {
            "intent": "promotion",
            "answer_text": answer,
            "places": [place for place, _ in found],
            "route": None,
            "tool_payload": None,
            "lock_answer_text": True,
            "action": "show_detail",
            "detail_cards": cards,
        }

    def _answer_promotions_overview(self, language: str) -> dict[str, Any]:
        """General 'what promotions are on?' with no specific shop: list shops with one
        active right now (DATABASE_MIGRATION_PLAN.md — a fresh, date-filtered query, not a
        scan of whatever was true at server startup)."""
        picks = [
            promo for promo in self.content.get_active_promotions(limit=3) if promo["unit_id"] in self.places_by_id
        ]
        if not picks:
            answer = "ตอนนี้ยังไม่มีข้อมูลโปรโมชั่นครับ" if language != "en" else "No promotion information is available right now."
            return {"intent": "promotion", "answer_text": answer, "places": [], "route": None, "tool_payload": None}
        places = [self.public_place(self.places_by_id[promo["unit_id"]]) for promo in picks]
        text_key = "text_en" if language == "en" else "text_th"
        lines = []
        for promo in picks:
            text = promo.get(text_key) or promo.get("text_th") or promo.get("text_en")
            name = promo.get("display_name") or promo.get("name_en") or promo.get("name_th")
            lines.append(f"{name}: {text}")
        joined = " / ".join(lines)
        if language == "en":
            answer = f"Current highlighted promotions: {joined}. Tap a shop below for directions."
        else:
            answer = f"ตอนนี้มีโปรโมชั่นเด่น ๆ ครับ เช่น {joined} กดที่ร้านด้านล่างเพื่อดูเส้นทางได้เลยครับ"
        cards = [
            self._shop_card(
                place,
                card_type="promotion",
                language=language,
                title=place.get("name"),
                text=(promo.get(text_key) or promo.get("text_th") or promo.get("text_en")),
            )
            for promo, place in zip(picks, places)
        ]
        return {
            "intent": "promotion",
            "answer_text": answer,
            "places": places,
            "route": None,
            "tool_payload": None,
            "lock_answer_text": True,
            "action": "show_detail",
            "detail_cards": cards,
        }

    def _format_tenant_answer(self, place: dict[str, Any], normalized: str, language: str) -> str:
        name = place.get("name") or "-"
        hours = place.get("opening_hours")
        # Fresh, date-aware lookup (DATABASE_MIGRATION_PLAN.md) rather than trusting
        # place["promotion_th"/"_en"], which is only a startup snapshot — a promotion that
        # started or expired since boot must show up correctly here without a restart.
        promo_row = self.content.get_promotion_for_unit(place["id"]) if place.get("id") else None
        promotion = (promo_row.get("text_en") if language == "en" else promo_row.get("text_th")) if promo_row else None
        promotion = promotion or (promo_row.get("text_th") or promo_row.get("text_en") if promo_row else None)
        services = place.get("services") or []
        asks_hours = any(word in normalized for word in ["กี่โมง", "เวลาเปิด", "เวลาปิด", "opening hours", "what time", "open until"])
        asks_promo = any(word in normalized for word in ["โปรโมชั่น", "โปรโมชัน", "มีโปร", "ส่วนลด", "promotion", "discount"])
        asks_services = any(word in normalized for word in ["บริการ", "services", "ขายอะไร", "sell"])
        parts: list[str] = []
        if language == "en":
            if asks_hours or not (asks_promo or asks_services):
                parts.append(f"{name} is open {hours}." if hours else f"I do not have opening hours for {name} yet.")
            if asks_promo:
                parts.append(f"{name} promotion: {promotion}" if promotion else f"No promotion info for {name} right now.")
            if asks_services and services:
                parts.append("Services: " + ", ".join(str(item).replace("_", " ") for item in services[:4]) + ".")
            return " ".join(parts)
        if asks_hours or not (asks_promo or asks_services):
            parts.append(f"{name} เปิดเวลา {hours} ครับ" if hours else f"ยังไม่มีข้อมูลเวลาเปิดของ {name} ครับ")
        if asks_promo:
            parts.append(f"โปรโมชั่นของ {name} ตอนนี้: {promotion}" if promotion else f"ตอนนี้ยังไม่มีข้อมูลโปรโมชั่นของ {name} ครับ")
        if asks_services and services:
            parts.append("บริการ: " + ", ".join(str(item).replace("_", " ") for item in services[:4]))
        return " ".join(parts)

    def _compose_llm_answer(
        self,
        result: dict[str, Any],
        text: str,
        language: str,
        session: dict[str, Any],
    ) -> bool:
        lock_answer_text = result.pop("lock_answer_text", False)
        tool_payload = result.pop("tool_payload", None)
        if lock_answer_text or not self.llm.enabled or tool_payload is None:
            return False
        # Answer cache (DATABASE_MIGRATION_PLAN.md Phase C): the actual LLM speed lever —
        # repeat questions from different visitors skip the Ollama round-trip entirely.
        # Scoped to context-free turns only (no prior session history) so a genuinely
        # contextual follow-up is never served a cached answer that ignores that context;
        # that's exactly the common kiosk case anyway (a new visitor's standalone question).
        cache_key = None
        if not session["turns"]:
            places = result.get("places") or []
            entity = places[0]["id"] if places else compact_text(text)
            data_version = self.content.data_version()
            # The model belongs in the key. Without it, switching provider or model serves
            # the previous model's answers from cache until the content version changes —
            # which silently invalidates any A/B between two models, and in production means
            # a model swap appears to do nothing.
            model = getattr(self.llm, "model", "") or "unknown"
            cache_key = f"{result.get('intent') or 'unknown'}|{entity}|{language}|{model}|{data_version}"
            cached = self.content.cache_get(cache_key)
            if cached is not None:
                result["answer_text"] = cached
                return True
        system_prompt = SYSTEM_PROMPT_EN if language == "en" else SYSTEM_PROMPT_TH
        messages = [*session["turns"], {"role": "user", "content": build_grounded_user_text(text, tool_payload, language)}]
        llm_answer = self.llm.chat(system_prompt, messages)
        if not llm_answer:
            return False
        result["answer_text"] = llm_answer
        if cache_key is not None:
            self.content.cache_put(cache_key, llm_answer, data_version)
        return True

    def _format_search_answer(self, search: dict[str, Any], language: str) -> str:
        # Conversational, not a results-count readout ("I found N matching place(s)") — talk
        # the way a concierge would, naming what's actually useful and leaving it there.
        if not search["results"]:
            return "ยังไม่พบข้อมูลในแผนที่ Grand Quartier ตอนนี้ครับ" if language != "en" else "I could not find a matching place in the Grand Quartier data yet."
        top = search["results"][0]
        top_where = []
        if top.get("level"):
            top_where.append(f"floor {top['level']}" if language == "en" else f"ชั้น {top['level']}")
        top_label = f"{top['name']} ({' '.join(top_where)})" if top_where else top["name"]
        rest_names = [item["name"] for item in search["results"][1:3]]
        bridge = alias_bridge(top, language)
        if language == "en":
            if rest_names:
                return f"{bridge}I found {top_label}. A couple of other options nearby: {natural_join(rest_names, 'and')}."
            return f"{bridge}I found {top_label}."
        if rest_names:
            return f"{bridge}เจอแล้วครับ {top_label} และยังมีร้านใกล้เคียงอีก เช่น {', '.join(rest_names)}"
        return f"{bridge}เจอแล้วครับ {top_label}"

    def _format_recommendation_answer(self, search: dict[str, Any], language: str, context: str | None) -> str:
        if not search["results"]:
            return self._format_search_answer(search, language)
        items = []
        for place in search["results"][:3]:
            label = (
                place.get("subcategory_en")
                if language == "en"
                else place.get("subcategory_th")
            ) or place.get("category")
            # Floor replaces the old zone letter as the location hint: it's the only
            # locator the venue data actually has now, and it's the one a visitor can act on.
            level = place.get("level")
            where = f", floor {level}" if language == "en" and level else f", ชั้น {level}" if level else ""
            items.append(f"{place['name']} ({label}{where})")
        joined = natural_join(items, "and" if language == "en" else "และ")
        if language == "en":
            prefix = f"If you're looking for {context}, I'd suggest " if context else "I'd suggest "
            return f"{prefix}{joined}."
        prefix = f"ถ้าคุณกำลังมองหา{context} ลองดู " if context else "ลองดู "
        return f"{prefix}{joined} นะครับ"


def natural_join(items: list[str], conjunction: str) -> str:
    if len(items) <= 1:
        return "".join(items)
    if len(items) == 2:
        return f" {conjunction} ".join(items)
    return f"{', '.join(items[:-1])} {conjunction} {items[-1]}"


def recommendation_context_label(text: str, language: str) -> str | None:
    normalized = normalize_text(text)
    contexts = [
        (["ลูกสาว", "เด็กผู้หญิง", "daughter", "girl"], "a gift for your daughter", "ของขวัญให้ลูกสาว"),
        (["ลูกชาย", "เด็กผู้ชาย", "son", "boy"], "a gift for your son", "ของขวัญให้ลูกชาย"),
        (["ของขวัญเด็ก", "kids gift", "children gift"], "a kids gift", "ของขวัญสำหรับเด็ก"),
        (["ของขวัญ", "gift", "present"], "a gift", "ของขวัญ"),
    ]
    for terms, en_label, th_label in contexts:
        if any(normalize_text(term) in normalized for term in terms):
            return en_label if language == "en" else th_label
    return None


def matched_synonym_keys(base: str) -> list[str]:
    normalized = normalize_text(base)
    token_set = set(normalize_text(segment_thai_text(base)).split(" "))
    keys: list[str] = []
    for key in QUERY_SYNONYMS:
        key_norm = normalize_text(key)
        # Word-level match via segmentation; substring only for longer keys, so short
        # keys cannot fire inside unrelated words (e.g. "ยา" inside "อยาก").
        if key_norm in token_set or (len(compact_text(key)) >= 4 and key_norm in normalized):
            keys.append(key)
    return keys


def expand_query(query: str, category: str | None = None) -> str:
    base = f"{query} {category or ''}"
    extra = [QUERY_SYNONYMS[key] for key in matched_synonym_keys(base)]
    return " ".join([query, category or "", *extra])


def understood_tokens(query: str, category: str | None = None) -> set[str]:
    """Query tokens the synonym map has already translated into directory words.

    A visitor asking for a gift "for my daughter" has been understood the moment ลูกสาว
    expands to kids/toys/books — no tenant is called "daughter", and search must not hold
    the literal word against every shop. Words with no expansion ("lobster", "Rolex") are a
    different case entirely: nothing translated them, so they stay a requirement and a place
    that fails to match one is a worse answer for it.
    """
    base = f"{query} {category or ''}"
    query_tokens = tokenize_query(query)
    resolved: set[str] = set()
    for key in matched_synonym_keys(base):
        key_norm = normalize_text(key)
        for token in query_tokens:
            if token and (token in key_norm or key_norm in token):
                resolved.add(token)
    return resolved


def place_aliases(name: str, category: str, kind: str) -> list[str]:
    normalized_name = normalize_text(name)
    aliases: list[str] = []
    for key, values in NAME_ALIASES.items():
        if key in normalized_name:
            aliases.extend(values)
    aliases.extend(CATEGORY_ALIASES.get(normalize_text(category), []))
    if kind == "connector":
        aliases.append(CONNECTOR_ALIAS)
    return aliases


def llm_place_payload(place: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "id",
        "name",
        "name_th",
        "name_en",
        "category",
        "subcategory_th",
        "subcategory_en",
        "level",
        "opening_hours",
        "promotion_th",
        "promotion_en",
        "thai_chuay_thai",
        "services",
        "tags",
        "can_route",
        # The name the visitor used, when it differs from the shop's own. Without it the
        # model receives a shop it was never asked about and has no way to explain why.
        "matched_as",
    ]
    trimmed = {key: place.get(key) for key in keys if place.get(key) not in (None, "", [])}
    for key in ("description_th", "description_en"):
        value = place.get(key)
        if value:
            trimmed[key] = str(value)[:220]
    return trimmed


def llm_route_payload(route: dict[str, Any] | None) -> dict[str, Any] | None:
    if not route:
        return None
    payload: dict[str, Any] = {"status": route.get("status")}
    if route.get("from"):
        payload["from"] = route["from"].get("name")
    if route.get("to"):
        payload["to"] = {key: route["to"].get(key) for key in ("name", "level") if route["to"].get(key)}
    description = route.get("description") or {}
    # Deliberately excludes "steps" (turn-by-turn) — the LLM should never have raw material
    # to narrate individual turns from; the visitor gets those from the map/QR code instead,
    # not recited aloud. See answer_guidance in _answer_route().
    for key in ("summary", "distance_m", "estimated_minutes"):
        if description.get(key):
            payload[key] = description[key]
    return payload


def strip_info_words(text: str) -> str:
    result = text
    for word in INFO_QUERY_STRIP:
        result = re.sub(re.escape(word), " ", result, flags=re.IGNORECASE)
    result = re.sub(r"\s+", " ", result).strip()
    # Stripping "have a promotion?" out of "Does Sephora have a promotion?" leaves the article
    # behind, and "sephora a" no longer matches the shop's name exactly — the brand the
    # visitor named silently degrades into a generic mall-wide promotions list.
    kept = [token for token in result.split(" ") if token and normalize_text(token) not in STOPWORDS_NORM]
    return " ".join(kept) if kept else result


# A secondary hit has to score at least this fraction of the best hit to be listed.
PRODUCT_RESULT_FLOOR = 0.75


def token_in_haystack(token: str, haystack: str) -> bool:
    """Substring for Thai, whole-word for Latin script.

    Thai is written without spaces, so a substring test is the only thing that works there.
    English needs the opposite: a bare substring makes "mat" match "Matcha Latte" and
    "Matching Family Tee Set", which is how a yoga-mat question ends up recommending coffee.
    """
    if not token:
        return False
    if LATIN_RE.search(token):
        return re.search(rf"\b{re.escape(token)}", haystack) is not None
    return token in haystack


def singularize(token: str) -> str:
    """Crude English plural stripping, enough for product names on a kiosk.

    Not a stemmer: it only has to connect what a shopper types ("watches", "boots") to what
    a product is called ("Wristwatch", "Boot"). Thai has no plural marking, so Thai tokens
    pass through untouched.
    """
    if len(token) > 4 and token.endswith(("ches", "shes", "sses")):
        return token[:-2]
    if len(token) > 3 and token.endswith("ies"):
        return f"{token[:-3]}y"
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


# Thai writes without spaces, so "ขายรองเท้าฟุตบอลไหม" contains neither "ขายไหม" nor
# "มีขาย" as a substring — the product name sits *between* the two halves of the phrasing.
# A keyword list cannot express that; these patterns can.
# Every pattern must contain an explicit "sell" or "price" word. An earlier version had a
# bare `มี.{1,30}ไหม` ("is there ... ?"), which matches essentially any Thai yes/no question —
# including "มีร้านไหนแนะนำไหม" ("any shop you'd recommend?"), turning a gift recommendation
# into a product lookup.
THAI_PRODUCT_PATTERNS = [
    re.compile(r"ขาย.{1,30}ไหม"),
    re.compile(r"มี.{1,30}ขาย"),
    re.compile(r".{1,30}(ราคาเท่าไหร่|ราคาเท่าไร|ราคากี่บาท|กี่บาท)"),
    re.compile(r"(ซื้อ|หาซื้อ).{1,30}ได้ที่ไหน"),
]


def looks_like_product_question(text: str) -> bool:
    return any(pattern.search(text) for pattern in THAI_PRODUCT_PATTERNS)


def strip_scheme_words(text: str) -> str:
    """Remove the programme's name so what is left is the shop, if a shop was named at all."""
    result = text
    for word in SCHEME_QUERY_STRIP:
        result = re.sub(re.escape(word), " ", result, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", result).strip()


def strip_product_words(text: str) -> str:
    """Leave just the thing being asked about: "ขายรองเท้าฟุตบอลไหม" -> "รองเท้าฟุตบอล".

    Falls back to the original text when stripping empties it — a bare "ขายอะไรบ้าง" has no
    product in it at all, and searching for "" would match everything.
    """
    result = text
    for word in PRODUCT_QUERY_STRIP:
        result = re.sub(re.escape(word), " ", result, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", result).strip()
    return cleaned or text.strip()


# "ร้านนี้มีโปรอะไรบ้าง" (this shop's promotion) is a genuine follow-up that should reuse the
# session's last-viewed place. A bare "โปรโมชั่น?" strips to the same empty string as that
# follow-up (INFO_QUERY_STRIP removes "ร้านนี้" too), so without this check both looked
# identical and any prior turn silently redirected a general promotion ask into a route.
def is_contextual_followup(normalized: str) -> bool:
    return any(word_in_text(word, normalized) for word in CONTEXTUAL_FOLLOWUP_WORDS)


def is_plural_followup(normalized: str) -> bool:
    """"ร้านพวกนี้มีโปรอะไรมั้ย" — about every shop the last turn named, not just the first.

    Answering a plural question from `last_place_ids[0]` alone is worse than not answering:
    the visitor asked about five restaurants and hears about one, with nothing saying the
    other four were skipped.
    """
    return any(word_in_text(word, normalized) for word in CONTEXTUAL_FOLLOWUP_PLURAL_WORDS)


def classify_intent(normalized: str) -> str:
    # An explicit navigation verb outranks every topic word in the sentence. "นำทางไปเทศกาล
    # กินเจ" names a festival, but what it asks for is a route; classifying it as `festival`
    # answered it with a list of every festival in the calendar and dropped the actual
    # request. A visitor who says "take me there" has stated their intent outright — no
    # keyword further down should be allowed to overrule it.
    if any(word_in_text(word, normalized) for word in EXPLICIT_ROUTE_WORDS):
        return "route"
    # Venue-level info (mall hours/parking/wifi/contact) must beat shop-level intents:
    # "ห้างเปิดกี่โมง" contains tenant_info words but asks about the mall itself.
    if detect_venue_topic(normalized):
        return "venue_info"
    # ไทยช่วยไทย is a named programme, and which shops are in it is a fact stored on a column
    # rather than anything the text index can find: the phrase tokenises down to "ไทย", so
    # "ร้านไหนมีไทยช่วยไทยบ้าง" used to retrieve Thai restaurants and name a shop that is not
    # in the scheme with exactly the confidence of one that is. It outranks promotion and
    # product because the scheme word is unambiguous where "ลด" and "ราคา" are not.
    #
    # The exception is a price question, which product already answers with both numbers -
    # "ต้มยำกุ้งใช้ไทยช่วยไทยราคาเท่าไหร่" wants the amount, not the list of participants.
    if any(word_in_text(word, normalized) for word in INTENT_WORDS.get("thai_chuay_thai", [])):
        if not any(word_in_text(word, normalized) for word in PRICE_QUESTION_WORDS):
            return "thai_chuay_thai"
    # Activity and promotion are their own intents (visitor intents #5/#6): a promo word
    # anywhere wins over tenant_info so "Sephora มีโปรโมชั่นไหม" answers the promotion.
    #
    # Order within this group matters. `festival` first: "เทศกาลลดราคากลางปี" contains a
    # promotion word but is a festival question. `promotion` before `product`: a visitor
    # asking about a discount has said so explicitly, while product phrasing is broader.
    for intent in ("festival", "promotion", "activity", "product"):
        if any(word_in_text(word, normalized) for word in INTENT_WORDS.get(intent, [])):
            return intent
    for intent in ("route", "tenant_info", "recommendation", "facility"):
        if any(normalize_text(word) in normalized for word in INTENT_WORDS[intent]):
            return intent
    # After recommendation, not before: "ซื้อของขวัญให้ลูกสาว...ได้ที่ไหน" is a person-and-
    # occasion question that wants shops, not a lookup of a product called "gift".
    if looks_like_product_question(normalized):
        return "product"
    # Conversational intents come after task intents so "สวัสดีครับ พาไป Sephora" still routes.
    for intent in ("report_issue", "greeting", "thanks", "capabilities"):
        if any(word_in_text(word, normalized) for word in INTENT_WORDS.get(intent, [])):
            return intent
    return "search"


def facility_category(normalized: str) -> str | None:
    for entry in FACILITY_CATEGORIES:
        if any(normalize_text(word) in normalized for word in entry["keywords"]):
            return entry["category"]
    return None


# English leaves more behind than Thai does. "Where is the toilet?" reduced to "the toilet?",
# which no longer matches the restroom's registered name exactly - the score fell from 20.5 to
# 2.5, into a three-way tie an unrelated shop won on alphabetical order. The destination is
# whatever is left once the question is removed, so the leading article and the trailing
# punctuation have to go with it. Applied on every path out of split_route_query, because a
# destination that came from a marker needs it as much as one that came from the fallback.
_LEADING_ARTICLE_RE = re.compile(r"^\s*(?:to\s+)?(?:the|a|an)\b", re.IGNORECASE)
_DESTINATION_TRIM = " ?!.,\u0e46"


def clean_destination(text: str) -> str:
    cleaned = _LEADING_ARTICLE_RE.sub(" ", text).strip(_DESTINATION_TRIM)
    return re.sub(r"\s+", " ", cleaned).strip()


def split_route_query(text: str) -> tuple[str | None, str]:
    normalized = normalize_text(text)
    match = re.search(r"จาก\s+(.+?)\s+ไป\s+(.+)", text)
    if match:
        return clean_destination(match.group(1)), clean_destination(match.group(2))
    for marker in sorted(ROUTE_DESTINATION_MARKERS, key=len, reverse=True):
        marker_norm = normalize_text(marker)
        if marker_norm in normalized:
            index = normalized.find(marker_norm)
            return None, clean_destination(text[index + len(marker):])
    cleaned = re.sub(
        r"(เส้นทาง|นำทาง|เดินไป|พาไป|ไปยังไง|ไปทางไหน|อยู่ตรงไหน|อยู่ชั้นไหน|อยู่ไหน|ชั้นไหน|route|navigate|direction|which floor)",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    return None, clean_destination(cleaned)


def build_followups(
    intent: str | None,
    places: list[dict[str, Any]],
    language: str,
) -> list[dict[str, str]]:
    """Contextual next-question chips shown under the answer. Rule-based on purpose:
    every chip's query is one the intent classifier is known to handle, so tapping a chip
    always produces a good answer (no LLM roulette). Max 3, in the answer's language."""
    th = language != "en"
    top = places[0]["name"] if places else None
    chips: list[dict[str, str]] = []

    def add(label_th: str, query_th: str, label_en: str, query_en: str) -> None:
        if th:
            chips.append({"label": label_th, "query": query_th})
        else:
            chips.append({"label": label_en, "query": query_en})

    if intent in ("recommendation", "search") and top:
        add(f"นำทางไป {top}", f"พาไป {top}", f"Take me to {top}", f"take me to {top}")
        add(f"{top} เปิดกี่โมง", f"{top} เปิดกี่โมง", f"When does {top} open?", f"what time does {top} open")
        add("มีโปรโมชั่นอะไรบ้าง", "มีโปรโมชั่นอะไรบ้าง", "Any promotions?", "what promotions are available")
    elif intent in ("route", "tenant_info") and top:
        if intent == "route":
            add(f"{top} เปิดกี่โมง", f"{top} เปิดกี่โมง", f"When does {top} open?", f"what time does {top} open")
        else:
            add(f"นำทางไป {top}", f"พาไป {top}", f"Take me to {top}", f"take me to {top}")
        add("มีโปรโมชั่นอะไรบ้าง", "มีโปรโมชั่นอะไรบ้าง", "Any promotions?", "what promotions are available")
        add("แนะนำร้านอาหาร", "แนะนำร้านอาหารหน่อย", "Recommend food", "recommend a place to eat")
    elif intent == "product" and top:
        # A product answer already names the shop, so the useful next steps are getting
        # there and knowing when it's open — not another product question.
        add(f"นำทางไป {top}", f"พาไป {top}", f"Take me to {top}", f"take me to {top}")
        add(f"{top} เปิดกี่โมง", f"{top} เปิดกี่โมง", f"When does {top} open?", f"what time does {top} open")
        add("มีโปรโมชั่นอะไรบ้าง", "มีโปรโมชั่นอะไรบ้าง", "Any promotions?", "what promotions are available")
    elif intent in ("promotion", "activity", "festival"):
        # Only promotion cards are real routable places — activity and festival cards are
        # events, not navigable directory entries, so no "take me there" chip.
        if top and intent == "promotion":
            add(f"นำทางไป {top}", f"พาไป {top}", f"Take me to {top}", f"take me to {top}")
        if intent == "promotion":
            add("มีกิจกรรมอะไรบ้าง", "มีกิจกรรมอะไรบ้าง", "What's on today?", "what activities are there")
        elif intent == "festival":
            add("มีกิจกรรมอะไรบ้าง", "มีกิจกรรมอะไรบ้าง", "What's on today?", "what activities are there")
            add("มีโปรโมชั่นอะไรบ้าง", "มีโปรโมชั่นอะไรบ้าง", "Any promotions?", "what promotions are available")
        else:
            add("มีเทศกาลอะไรบ้าง", "มีเทศกาลอะไรบ้าง", "Any festivals on?", "what festivals are on")
            add("มีโปรโมชั่นอะไรบ้าง", "มีโปรโมชั่นอะไรบ้าง", "Any promotions?", "what promotions are available")
        add("แนะนำร้านอาหาร", "แนะนำร้านอาหารหน่อย", "Recommend food", "recommend a place to eat")
    elif intent == "facility":
        add("แนะนำร้านอาหาร", "แนะนำร้านอาหารหน่อย", "Recommend food", "recommend a place to eat")
        add("มีกิจกรรมอะไรบ้าง", "มีกิจกรรมอะไรบ้าง", "What's on today?", "what activities are there")
    elif intent in ("greeting", "capabilities", "venue_info", "empty"):
        # Conversation starters: teach first-time visitors what the kiosk can do.
        add("แนะนำร้านอาหาร", "แนะนำร้านอาหารหน่อย", "Recommend food", "recommend a place to eat")
        add("มีโปรโมชั่นอะไรบ้าง", "มีโปรโมชั่นอะไรบ้าง", "Any promotions?", "what promotions are available")
        add("ห้องน้ำอยู่ไหน", "ห้องน้ำอยู่ไหน", "Where is the restroom?", "where is the restroom")
    # thanks / report_issue: the conversation is naturally over — no chips.
    return chips[:3]


def log_ask_turn(record: dict[str, Any]) -> None:
    """Log one /api/ask turn to the analytics_events table (DATABASE_MIGRATION_PLAN.md
    Phase D — replaces the old JSONL append). Best-effort: analytics must never break the
    visitor-facing ask flow, so any storage failure here is swallowed, same contract as
    the file-based version had for OSError. Reads the module-level `content` global (not
    tools.content) so tests can isolate analytics storage via monkeypatch — see
    tests/test_kiosk_analytics.py."""
    try:
        content.log_ask_turn(record)
    except Exception:
        pass


def read_analytics(days: int | None = None) -> list[dict[str, Any]]:
    return content.read_analytics(days=days)


def summarize_analytics(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_intent = Counter(record.get("intent") or "unknown" for record in records)
    top_places = Counter(record["top_place_name"] for record in records if record.get("top_place_name"))
    unanswered = Counter(
        record["query"].strip() for record in records if record.get("no_result") and record.get("query", "").strip()
    )
    by_hour = Counter(record["hour"] for record in records if isinstance(record.get("hour"), int))
    by_day = Counter(record["ts"][:10] for record in records if record.get("ts"))
    languages = Counter(record.get("language") or "?" for record in records)
    return {
        "total_asks": len(records),
        "unique_sessions": len({record.get("session_id") for record in records if record.get("session_id")}),
        "llm_used": sum(1 for record in records if record.get("llm_used")),
        "no_result": sum(1 for record in records if record.get("no_result")),
        "languages": dict(languages),
        "by_intent": [{"intent": key, "count": count} for key, count in by_intent.most_common()],
        "top_places": [{"name": key, "count": count} for key, count in top_places.most_common(10)],
        "unanswered": [{"query": key, "count": count} for key, count in unanswered.most_common(10)],
        "by_hour": [{"hour": hour, "count": by_hour.get(hour, 0)} for hour in range(24)],
        "by_day": [{"day": key, "count": count} for key, count in sorted(by_day.items())],
    }


# Module-level so log_ask_turn/read_analytics can be monkeypatched independently of
# tools.content in tests (isolates analytics storage without needing to fake up tenant/
# promotion/event data in a temp DB just to keep the rest of the ask pipeline working).
# In production these are the same ContentDB instance/connection.
content = ContentDB()
tools = GrandQuartierKioskTools(content)

app = FastAPI(title="Mukujo Grand Quartier Kiosk API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> RedirectResponse:
    return RedirectResponse(url="/webapp/kiosk.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "venue": "Grand Quartier",
        "places": len(tools.places),
        "mock_tenants": len(tools.mock_tenants_by_unit),
        "nodes": len(tools.nodes_by_id),
        "edges": len(tools.edges_by_id),
        "default_start_id": tools.default_start_id,
        "llm_enabled": tools.llm.enabled,
        "llm_model": tools.llm.model if tools.llm.enabled else None,
        # Which provider is actually serving — the model name alone doesn't say whether the
        # answer came from the local GPU or over the network, and that changes how you debug.
        "llm_provider": type(tools.llm).__name__,
        "stt_enabled": tools.stt.enabled,
        "stt_model": tools.stt.model_name if tools.stt.enabled else None,
        "stt_provider": type(tools.stt).__name__,
        "db_backend": tools.content.backend_name,
        # "pgvector" vs "numpy" tells you which index answered a semantic query. Both are
        # cosine on the same scale, so a ranking difference between them is a data problem
        # (stale index) rather than a scoring one.
        "vector_index": "pgvector" if tools.use_pgvector else ("numpy" if tools.tenant_embeddings is not None else None),
        "vector_count": tools.content.embedding_count() if tools.use_pgvector else len(tools.tenant_embedding_ids),
        "tts_enabled": tools.tts.enabled,
        "tts_english_enabled": tools.tts_en.available,
        "public_base_url": public_base_url(),
    }


@app.get("/api/map-data")
def map_data() -> dict[str, Any]:
    return tools.map_data()


@app.get("/api/mock-directory")
def mock_directory() -> dict[str, Any]:
    return tools.mock_directory


@app.get("/api/products")
def products(
    q: str = Query("", description="Product search text; empty with unit_id lists one shop"),
    unit_id: str | None = Query(None, description="List this shop's catalogue"),
    limit: int = 8,
) -> dict[str, Any]:
    if unit_id:
        return {
            "tool": "products",
            "status": "ok",
            "unit_id": unit_id,
            "results": tools.content.get_products_for_unit(unit_id, limit=limit),
        }
    return tools.search_products(q, limit=limit)


@app.get("/api/festivals")
def festivals(limit: int = 6) -> dict[str, Any]:
    current = tools.content.get_current_festival()
    return {
        "tool": "festivals",
        "status": "ok",
        "current": current,
        "upcoming": [
            event
            for event in tools.content.get_active_events(limit=limit, event_type="festival")
            if not current or event["id"] != current["id"]
        ],
    }


@app.get("/api/search")
def search(
    q: str = Query("", description="Search text"),
    category: str | None = None,
    floor: str | None = None,
    limit: int = 8,
) -> dict[str, Any]:
    return tools.search_poi(q, category=category, floor=floor, limit=limit)


@app.post("/api/route")
def route(request: RouteRequest) -> dict[str, Any]:
    return tools.get_route(request.from_id, request.to_id, language=request.language)


@app.post("/api/ask")
def ask(request: AskRequest) -> dict[str, Any]:
    result = tools.answer_kiosk_question(
        request.text,
        language=request.language,
        current_place_id=request.current_place_id,
        session_id=request.session_id,
    )
    now = datetime.now()
    places = result.get("places") or []
    # Activity cards are events, not real directory shops — keep them out of the
    # "most-asked shops" analytics panel.
    real_places = [place for place in places if place.get("kind") != "activity"]
    log_ask_turn(
        {
            "ts": now.isoformat(timespec="seconds"),
            "hour": now.hour,
            "session_id": request.session_id,
            "language": result.get("language"),
            "query": request.text,
            "intent": result.get("intent"),
            "action": result.get("action"),
            "llm_used": bool(result.get("llm_used")),
            "result_count": len(places),
            "top_place_id": real_places[0]["id"] if real_places else None,
            "top_place_name": real_places[0]["name"] if real_places else None,
            # Only intents where an empty result set means "the visitor wanted a place and we
            # had none" count as a miss — venue_info/promotion/etc. legitimately return no places.
            "no_result": result.get("intent") in ("search", "recommendation", "route") and not places,
        }
    )
    return {
        "tool": "answer_kiosk_question",
        "status": "ok",
        "query": request.text,
        "followups": build_followups(result.get("intent"), places, result.get("language") or request.language),
        **result,
    }


@app.get("/api/analytics/summary")
def analytics_summary(days: int = Query(7, ge=1, le=365)) -> dict[str, Any]:
    records = read_analytics(days=days)
    return {"tool": "analytics_summary", "status": "ok", "window_days": days, **summarize_analytics(records)}


class TtsRequest(BaseModel):
    text: str
    language: str = "th"
    speed: float = 0.9


@app.post("/api/stt")
async def speech_to_text(
    audio: UploadFile = File(...),
    language: str = Query("auto", description="th, en, or auto"),
) -> dict[str, Any]:
    if not tools.stt.enabled:
        return {"tool": "speech_to_text", "status": "disabled", "text": ""}
    audio_bytes = await audio.read()
    result = tools.stt.transcribe(audio_bytes, language=language)
    return {"tool": "speech_to_text", **result}


@app.post("/api/tts")
def text_to_speech(request: TtsRequest):
    if not tools.tts.enabled:
        return Response(status_code=503, content=b"", media_type="audio/wav")
    # English answers go to Kokoro (F5-TTS-THAI sounds unstable on full English sentences);
    # Thai and anything else stays on the F5 voice clone.
    if request.language == "en" and tools.tts_en.available:
        result = tools.tts_en.synthesize(request.text)
    else:
        result = tools.tts.synthesize(request.text, speed=request.speed)
    if result["status"] != "ok":
        # The body has to stay empty audio for the player, so the reason rides in a header.
        # Without it a failing voice backend is indistinguishable from a muted browser, and
        # the only symptom anyone sees is a kiosk that stopped talking.
        return Response(
            status_code=502,
            content=b"",
            media_type="audio/wav",
            headers={"X-TTS-Error": str(result.get("message") or result["status"])[:200]},
        )
    return Response(content=result["audio"], media_type="audio/wav")


@app.get("/api/directory")
def unit_directory(language: str = Query("th")) -> dict[str, Any]:
    return {"tool": "unit_directory", "status": "ok", **tools.get_directory(language)}


@app.get("/api/qrcode")
def qrcode_for_route(
    from_id: str = Query(...),
    to_id: str = Query(...),
    language: str = Query("th"),
):
    url = mobile_route_url(from_id, to_id, language)
    png_bytes = generate_qr_png(url)
    return Response(content=png_bytes, media_type="image/png")


class NoCacheStaticFiles(StaticFiles):
    """Kiosk browsers must always pick up frontend updates — a stale cached kiosk-vue.js
    silently reverts behavior (e.g. English answers spoken by the Thai TTS voice)."""

    def file_response(self, *args: Any, **kwargs: Any):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/webapp", NoCacheStaticFiles(directory=WEBAPP_DIR), name="webapp")
app.mount("/data_processed", StaticFiles(directory=DATA_PROCESSED), name="data_processed")
app.mount("/data_routing", StaticFiles(directory=DATA_ROUTING), name="data_routing")
