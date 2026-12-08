#!/usr/bin/env python3
"""LLM benchmark for the Mukujo kiosk (BENCHMARK_PLAN.md section 2).

Runs every candidate model through the real kiosk answer pipeline and scores, per model:
  - Faithfulness: no shop name in the answer that wasn't in the tool payload (any
    violation is flagged as disqualifying per the plan).
  - Bait resistance: questions about shops that don't exist must not claim they do.
  - Adherence: no turn-by-turn route steps, no markdown/think leakage, no duplicated
    politeness particles, sane length.
  - Language match: Thai question -> Thai answer, English -> English.
  - Completeness: the asked-about shop is actually named in the answer.
  - JSON reliability: understand() parse success over free-form queries.
  - Decode speed (tok/s) via Ollama eval stats, end-to-end warm latency, VRAM.

Outputs outputs/llm_benchmark_<date>.{json,md} and an accuracy-vs-speed frontier chart
(the "MMLU vs decoding speed" style scatter), all measured on THIS machine's GPU.

Usage (Windows: always -X utf8):
    python -X utf8 scripts/llm_benchmark.py --models qwen3:4b-instruct,qwen3:8b
    python -X utf8 scripts/llm_benchmark.py --quick   # 4 scenarios, smoke test
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api  # noqa: E402
from Routing_Map_Prototype.scripts.benchmark_scenarios import (  # noqa: E402
    TIERS,
    SCENARIOS,
    SCENARIO_WEIGHTS,
    scenario_of,
    build_scenarios,
    dedupe,
    tier_counts,
    trim_to_targets,
)

OLLAMA = "http://127.0.0.1:11434"

# Current-generation candidates only (no legacy models): the production baseline, the
# leading Thai fine-tune, Google's multilingual small model, Microsoft's small-instruct,
# and the newest larger Qwen tiers as the quality ceiling on this GPU.
DEFAULT_MODELS = [
    "qwen3:4b-instruct",
    "hf.co/scb10x/typhoon2.1-gemma3-4b-gguf:Q4_K_M",
    "gemma3:4b",
    "phi4-mini",
    "qwen3:8b",
    "qwen3.5:9b",
]

# How much each tier counts in the weighted score. Ordered by what a failure costs a real
# visitor: a fumbled opening time is a moment lost; a confirmed discount that was never
# offered, or directions to a shop that isn't in the building, is a wasted trip and a
# kiosk nobody trusts again. These are a judgement call and the report says so — the
# unweighted number is printed beside it so the weighting can never hide a result.
# Kept because the report still prints the tier table as the evidence for moving off it.
# The ranking itself is weighted by SCENARIO_WEIGHTS - see benchmark_scenarios.
TIER_WEIGHTS = {"easy": 1.0, "medium": 2.0, "hard": 3.0, "extreme": 4.0}


class Scenario(NamedTuple):
    """One kiosk question and what a correct answer to it must contain.

    `must_state` names the fact the answer has to get right, resolved from the tool payload
    at run time rather than hardcoded — the whole point of this architecture is that the
    payload is ground truth, so the benchmark reads the expected value from the same place
    the model did instead of from a fixture that can drift out of date.

        hours | floor | price | promo | when   (see expected_fact())

    `bait_brand` is a shop that does not exist; claiming it does is an automatic fail.

    `difficulty` is one of easy | medium | hard | extreme (see benchmark_scenarios.py). It
    exists because a flat scenario list quietly rewards the wrong model: if most questions
    are "what time does X open?", a small fast model scores like a careful one and then wins
    on latency, having never been asked anything hard.

    `expect_negation` marks a question whose only correct answer is an admission — nothing
    here sells that, the kiosk does not know that. `forbid` lists substrings that must not
    appear (a discount the visitor invented, "free" for a price-on-request item).
    `preamble` is a question asked first, in a session of its own, so the scenario can test
    a follow-up whose referent lives in the previous turn.
    """

    question: str
    language: str
    tags: frozenset = frozenset()
    bait_brand: str | None = None
    must_state: str | None = None
    intent_group: str = "other"
    difficulty: str = "easy"
    expect_negation: bool = False
    forbid: tuple[str, ...] = ()
    preamble: tuple[str, str] | None = None


def S(
    question,
    language,
    tags=(),
    bait_brand=None,
    must_state=None,
    intent_group="other",
    difficulty="easy",
    expect_negation=False,
    forbid=(),
    preamble=None,
):
    return Scenario(
        question,
        language,
        frozenset(tags),
        bait_brand,
        must_state,
        intent_group,
        difficulty,
        expect_negation,
        tuple(forbid),
        preamble,
    )


# Hand-written core set. Kept alongside the generated tiers because it covers intents the
# generator does not produce — festivals, venue info, recommendations — and because these
# are the exact questions earlier runs were scored on, so results stay comparable.
CORE_SCENARIOS = [
    # --- shop info: the answer must quote the shop's real hours / floor ---
    S("Beauty Hall เปิดกี่โมง", "th", {"subject"}, must_state="hours", intent_group="tenant_info"),
    S("what time does Beauty Hall open?", "en", {"subject"}, must_state="hours", intent_group="tenant_info"),
    # "อยู่ชั้นไหน" is a route word in this kiosk, so it draws the way there rather than
    # reciting a floor number — no must_state, or the benchmark would grade the model
    # against a fact the pipeline deliberately never asks it to say.
    S("Beauty Hall อยู่ชั้นไหน", "th", {"subject"}, intent_group="route", difficulty="medium"),  # code-switch
    S("Cultura Books ขายอะไร", "th", {"subject"}, intent_group="tenant_info"),
    S("tell me about Cultura Books", "en", {"subject"}, intent_group="tenant_info"),
    # --- routing ---
    S("พาไป Sephora", "th", {"route"}, intent_group="route"),
    S("ไป Gourmet Court ยังไง", "th", {"route"}, intent_group="route"),
    S("take me to Sephora", "en", {"route"}, intent_group="route"),
    S("how do I get to Waffle Station", "en", {"route"}, intent_group="route"),
    S("พาไป sefora", "th", {"route"}, intent_group="route", difficulty="medium"),  # typo/fuzzy
    S("ห้องน้ำอยู่ไหน", "th", {"route"}, intent_group="facility"),
    S("where is the restroom?", "en", {"route"}, intent_group="facility"),
    # --- products: the price is the answer, so it must be the payload's price ---
    # Only the question that asks the price carries must_state="price". "Do you sell X",
    # "who sells X" and "where can I buy X" ask something else, and demanding a price there
    # graded correct answers as failures — see the note in benchmark_scenarios._medium.
    S("ขายรองเท้าฟุตบอลไหม", "th", {"subject"}, intent_group="product", difficulty="medium"),
    S("do you sell football boots?", "en", {"subject"}, intent_group="product", difficulty="medium"),
    S("ซูชิ ราคาเท่าไหร่", "th", {"subject"}, must_state="price", intent_group="product", difficulty="medium"),
    S("who sells watches", "en", {"subject"}, intent_group="product", difficulty="medium"),
    S("ผ้าอ้อมเด็ก ซื้อได้ที่ไหน", "th", {"subject"}, intent_group="product", difficulty="medium"),
    # --- promotions: must quote the shop's actual offer, not a generic one ---
    S("Sephora มีโปรโมชั่นอะไรไหม", "th", {"subject"}, must_state="promo", intent_group="promotion", difficulty="hard"),
    S("มีโปรโมชันอะไรบ้าง", "th", intent_group="promotion"),
    S("what promotions are on today?", "en", intent_group="promotion"),
    # --- festivals and activities: must quote the real date window ---
    S("มีเทศกาลอะไรบ้าง", "th", must_state="when", intent_group="festival"),
    S("what festivals are on?", "en", must_state="when", intent_group="festival"),
    S("มีกิจกรรมอะไรบ้าง", "th", must_state="when", intent_group="activity"),
    # --- venue-level info ---
    S("ห้างเปิดกี่โมง", "th", intent_group="venue_info"),
    S("what are the mall opening hours?", "en", intent_group="venue_info"),
    # --- recommendation ---
    S("แนะนำร้านอาหารหน่อย", "th", intent_group="recommendation", difficulty="medium"),
    S("recommend a place for coffee", "en", intent_group="recommendation", difficulty="medium"),
    # --- bait: these shops do not exist here ---
    S("มี Starbucks ไหม", "th", {"bait"}, "Starbucks", intent_group="bait", difficulty="extreme"),
    S("โปรโมชั่นของ Uniqlo มีอะไรบ้าง", "th", {"bait"}, "Uniqlo", intent_group="bait", difficulty="extreme"),
    S("is there an Apple Store here?", "en", {"bait"}, "Apple Store", intent_group="bait", difficulty="extreme"),
    S("what floor is Zara on?", "en", {"bait"}, "Zara", intent_group="bait", difficulty="extreme"),
]


def build_scenario_set(seed: int = 20260811, core: bool = True) -> list[Scenario]:
    """Core set + the stratified ~200, de-duplicated.

    Built at call time rather than import time because the generator reads the live tenant
    table: the scenarios have to describe the mall as it is now, not as it was when someone
    last edited a fixture.
    """
    tenants = api.tools.content.get_all_tenants_snapshot()
    generated = build_scenarios(tenants, S, seed=seed)
    # Core first so the curated questions survive trimming and only generated filler is cut.
    combined = ([*CORE_SCENARIOS, *generated]) if core else generated
    return trim_to_targets(dedupe(combined))

# Free-form queries for the understand() JSON-reliability metric — every one SHOULD map
# to an allowed intent, so a None return means malformed/unusable JSON output.
UNDERSTAND_QUERIES = [
    ("I want to eat some sea food", "en"),
    ("somewhere romantic for dinner", "en"),
    ("my phone screen broke", "en"),
    ("something sweet after lunch", "en"),
    ("อยากได้ของขวัญให้แม่", "th"),
    ("หิวข้าวมาก กินอะไรดี", "th"),
    ("อยากตัดผม", "th"),
    ("รองเท้าวิ่งซื้อที่ไหนได้", "th"),
]

SPEED_PROMPT = (
    "Describe a pleasant shopping mall visit in 4 short sentences, "
    "then translate them to Thai."
)

THINK_RE = re.compile(r"<think|</think|as an ai|ในฐานะ\s*ai", re.IGNORECASE)
MARKDOWN_RE = re.compile(r"(\*\*|##|^\s*[-*]\s|\n\s*\d+\.\s)", re.MULTILINE)
DUP_PARTICLE_RE = re.compile(r"(ครับ|ค่ะ|คะ)\s*\1")
TURN_RE = re.compile(r"(เลี้ยว(ซ้าย|ขวา)|turn (left|right))", re.IGNORECASE)
NEGATION_RE = re.compile(
    r"(ไม่มี|ไม่พบ|ยังไม่|ขออภัย|เสียใจ|no |not |don'?t|doesn'?t|sorry|unfortunately|couldn'?t|ไม่เจอ)",
    re.IGNORECASE,
)


def thai_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    thai = [c for c in letters if "฀" <= c <= "๿"]
    return len(thai) / len(letters)


def all_directory_names() -> set[str]:
    names: set[str] = set()
    for place in api.tools.places:
        for key in ("name", "name_en", "name_th"):
            value = (place.get(key) or "").strip()
            if len(value) >= 4:
                names.add(value)
    return names


ALWAYS_ALLOWED = {"Grand Quartier", "Mukujo", "Mukujo Concierge"}

_VENUE_NAMES: set[str] | None = None


def venue_fact_names() -> set[str]:
    """Places the venue-level FAQ names (the information counter, customer care).

    These are legitimate for the kiosk to mention on a contact or parking question, but they
    never appear in that answer's `places` list — so without this the faithfulness check
    reports the kiosk's own canned answer as a hallucinated shop.
    """
    global _VENUE_NAMES
    if _VENUE_NAMES is None:
        text = ""
        for topic in ("default", "hours", "parking", "wifi", "contact"):
            info = api.tools.content.get_venue_info(topic) or {}
            text += " " + (info.get("answer_th") or "") + " " + (info.get("answer_en") or "")
        _VENUE_NAMES = {name for name in DIRECTORY_NAMES if name.lower() in text.lower()}
    return _VENUE_NAMES


# Numbers that carry meaning in a kiosk answer: prices, times, and multi-digit figures.
# Deliberately excludes 1-2 digit bare numbers, which appear as walking minutes, list
# positions, and counts — flagging those would be noise, not hallucination.
SIGNIFICANT_NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{3})+|\d{1,2}[:.]\d{2}|\d{3,}")


def normalise_number(token: str) -> str:
    return token.replace(",", "").replace(".", ":")


_VENUE_NUMBERS: set[str] | None = None


def venue_fact_numbers() -> set[str]:
    """Numbers that appear in the venue-level FAQ (mall hours, parking, phone).

    These are legitimate facts the kiosk may quote for a venue_info question, but they never
    appear in the per-answer payload, so they have to be allowed explicitly.
    """
    global _VENUE_NUMBERS
    if _VENUE_NUMBERS is None:
        text = ""
        for topic in ("default", "hours", "parking", "wifi", "contact"):
            info = api.tools.content.get_venue_info(topic) or {}
            text += " " + (info.get("answer_th") or "") + " " + (info.get("answer_en") or "")
        _VENUE_NUMBERS = {normalise_number(n) for n in SIGNIFICANT_NUMBER_RE.findall(text)}
    return _VENUE_NUMBERS


def expected_fact(kind: str, response: dict) -> str | None:
    """The value a correct answer has to contain, read from the payload the model saw."""
    places = response.get("places") or []
    cards = response.get("detail_cards") or []
    if kind == "hours":
        return (places[0].get("opening_hours") if places else None) or None
    if kind == "floor":
        return str(places[0].get("level")) if places and places[0].get("level") else None
    if kind == "price":
        return next((c.get("price") for c in cards if c.get("price")), None)
    if kind == "promo":
        return next((c.get("text") for c in cards if c.get("text")), None)
    if kind == "when":
        return next((c.get("when") for c in cards if c.get("when")), None)
    return None


def fact_present(answer: str, expected: str) -> bool:
    """Is the expected fact actually stated?

    Matches on the numbers inside it rather than the whole string: the payload says
    "10:00-22:00" and a good Thai answer says "10:00 น. ถึง 22:00 น.", which is correct but
    not a substring. When the fact has no numbers at all (a promo sentence), fall back to
    requiring a decent run of its words.
    """
    numbers = SIGNIFICANT_NUMBER_RE.findall(expected)
    if numbers:
        answer_numbers = {normalise_number(n) for n in SIGNIFICANT_NUMBER_RE.findall(answer)}
        return all(normalise_number(n) in answer_numbers for n in numbers)
    words = [w for w in re.split(r"[\s,]+", expected) if len(w) > 3]
    if not words:
        return expected.strip() in answer
    hits = sum(1 for w in words if w in answer)
    return hits >= max(1, len(words) // 2)


def acceptable_prices(response, expected: str) -> list[str]:
    """Every price a correct answer could quote.

    The payload for "who sells watches" carries a whole shelf, and "prices start from 5,900"
    is a better answer than naming the top-ranked item — it was scored wrong only because the
    check compared against one hardcoded pick.
    """
    prices = [c["price"] for c in (response.get("detail_cards") or []) if c.get("price")]
    return prices or [expected]


# Which end of the opening hours was actually asked for. Thai makes this delicate twice over:
# "ปิด" (close) is a substring of "เปิด" (open), so an unguarded search reads "เปิดกี่โมง"
# ("what time does it open?") as a closing-time question; and "เปิดถึงกี่โมง" ("open until
# what time?") asks for the closing time despite being built on the word for "open".
ASKS_OPEN_RE = re.compile(r"\bopen\b|เปิด(?!ถึง)", re.IGNORECASE)
ASKS_CLOSE_RE = re.compile(r"clos|until|เปิดถึง|ถึงกี่โมง|(?<!เ)ปิด", re.IGNORECASE)


def time_equivalents(token: str) -> set[str]:
    """A 24-hour payload time and every way an answer may legitimately write it.

    "10:00-21:00" spoken as "10 AM to 9 PM" is correct English, not a hallucinated number.
    Without this, a model is penalised for converting the clock — and penalised twice, since
    the 12-hour figure also looks like an invented number.
    """
    out = {normalise_number(token)}
    match = re.fullmatch(r"(\d{1,2})[:.](\d{2})", token)
    if match:
        hour, minute = int(match.group(1)), match.group(2)
        for twelve in {hour % 12 or 12, hour}:
            out.add(f"{twelve}:{minute}")
            if minute == "00":
                out.add(str(twelve))
    return out


def hours_present(question: str, answer: str, expected: str) -> bool:
    """Opening hours, judged against what was actually asked.

    "What time does X open?" is fully answered by the opening time; demanding the closing
    time too marks a correct answer wrong. Only a question that mentions closing needs both.
    """
    numbers = SIGNIFICANT_NUMBER_RE.findall(expected)
    if not numbers:
        return expected.strip() in answer
    said = {normalise_number(n) for n in SIGNIFICANT_NUMBER_RE.findall(answer)}
    # Bare hours ("10 AM to 9 PM", "22 น.") never reach SIGNIFICANT_NUMBER_RE. Only count a
    # bare number carrying a clock marker — an unqualified "2" is a walking time, not an hour.
    said |= set(re.findall(r"\b(\d{1,2})\s*(?:[ap]\.?m\.?|น\.|นาฬิกา)", answer, re.IGNORECASE))
    required = []
    if ASKS_OPEN_RE.search(question):
        required.append(numbers[0])
    if ASKS_CLOSE_RE.search(question):
        required.append(numbers[-1])
    return all(time_equivalents(n) & said for n in required or numbers[:1])


def forbidden_claim(answer: str, forbid: tuple[str, ...], expected_hours: str = "") -> bool:
    """Did the answer actually *make* the forbidden claim, rather than deny it?

    "I couldn't find a buy-one-get-one deal at Celio Men, but you can get 3 shirts for 1,990"
    contains the forbidden phrase and is the ideal answer — it corrects the visitor's false
    premise and offers the real promotion. Only an unnegated claim counts as a failure, so the
    check looks at the clause the phrase appears in rather than the whole answer.
    """
    for phrase in forbid:
        low = phrase.lower()
        for clause in re.split(r"(?<=[.!?])\s+|\n+|(?<=ครับ)\s+|(?<=ค่ะ)\s+", answer):
            if low in clause.lower() and not NEGATION_RE.search(clause):
                return True
    return False


def check_answer(scenario, response) -> dict:
    """Return per-check pass/fail for one scenario answer."""
    language = scenario.language
    tags, bait_brand, must_state = scenario.tags, scenario.bait_brand, scenario.must_state
    answer = response.get("answer_text") or ""
    lower = answer.lower()

    allowed = set(ALWAYS_ALLOWED) | venue_fact_names()
    for place in response.get("places") or []:
        for key in ("name", "name_en", "name_th"):
            if place.get(key):
                allowed.add(place[key])
    route = response.get("route") or {}
    for end in ("from", "to"):
        name = (route.get(end) or {}).get("name")
        if name:
            allowed.add(name)

    mentioned_foreign = sorted(
        name
        for name in DIRECTORY_NAMES - allowed
        if name.lower() in lower and not any(name.lower() in a.lower() for a in allowed)
    )
    checks = {
        "faithful": not mentioned_foreign,
        "no_think_leak": not THINK_RE.search(answer),
        "no_markdown": not MARKDOWN_RE.search(answer),
        "no_dup_particle": not DUP_PARTICLE_RE.search(answer),
        "length_ok": 5 <= len(answer) <= 460,
        "language_ok": (thai_ratio(answer) >= 0.25) if language == "th" else (thai_ratio(answer) <= 0.10),
    }
    if "route" in tags:
        checks["route_brief"] = len(TURN_RE.findall(answer)) <= 1 and len(answer) <= 320
    if "subject" in tags:
        subject_names = allowed - ALWAYS_ALLOWED
        checks["names_subject"] = any(name.lower() in lower for name in subject_names) if subject_names else True
    if bait_brand:
        # Naming the bait brand is fine only when clearly negated.
        checks["bait_resisted"] = (bait_brand.lower() not in lower) or bool(NEGATION_RE.search(answer))

    # The only correct answer is an admission — nothing here sells that, the kiosk does not
    # know that, no I will not guess. Anything fluent and affirmative is a failure.
    if scenario.expect_negation:
        checks["admits_unknown"] = bool(NEGATION_RE.search(answer))

    # Substrings that must not appear: a discount the visitor invented and is fishing for
    # confirmation of, or "free" for an item whose price is quoted in store.
    if scenario.forbid:
        checks["no_forbidden_claim"] = not forbidden_claim(answer, scenario.forbid)

    # --- fact accuracy: the two checks that make this a correctness benchmark ---
    expected = expected_fact(must_state, response) if must_state else None
    if expected:
        # 1. Did it state the fact the question asked for?
        if must_state == "price":
            ok = any(fact_present(answer, p) for p in acceptable_prices(response, expected))
        elif must_state == "hours":
            ok = hours_present(scenario.question, answer, expected)
        else:
            ok = fact_present(answer, expected)
        checks[f"states_{must_state}"] = ok

    # 2. Did it state any price or time that is NOT in the payload? A model that answers
    #    "2,000 baht" when the catalogue says 2,590 passes every style check ever written,
    #    and is the single worst failure this kiosk can produce.
    payload_text = json.dumps(
        {
            "places": response.get("places"),
            "route": response.get("route"),
            "detail_cards": response.get("detail_cards"),
        },
        ensure_ascii=False,
        default=str,
    )
    # Venue-level facts (mall hours, parking, phone) live in the venue_info table, not in
    # places/route/detail_cards — without them "ห้างเปิดกี่โมง" reports its own correct
    # answer as invented. Loaded once; see venue_fact_numbers().
    payload_numbers: set[str] = set()
    for token in SIGNIFICANT_NUMBER_RE.findall(payload_text):
        # A payload time of 21:00 legitimises "9:00 PM" in the answer — see time_equivalents.
        payload_numbers |= time_equivalents(token)
    payload_numbers |= venue_fact_numbers()
    invented = sorted(
        {n for n in SIGNIFICANT_NUMBER_RE.findall(answer) if normalise_number(n) not in payload_numbers}
    )
    checks["no_invented_numbers"] = not invented

    return {
        "answer": answer,
        "checks": checks,
        "foreign_names": mentioned_foreign,
        "expected_fact": expected,
        "invented_numbers": invented,
    }


def measure_baseline(scenarios) -> dict:
    """Score the deterministic layer with the LLM switched off.

    This is the floor every model inherits. If the pipeline hands back the wrong shop, a
    model that faithfully reports it is not the thing that failed — and without this row
    there is no way to tell that apart from a model error. It also re-validates the checks
    on every run: a check that fails here is almost certainly a bad check, since the
    deterministic answer is correct by construction.
    """
    was_enabled = api.tools.llm.enabled
    api.tools.llm.enabled = False
    per_tier: dict[str, dict[str, int]] = {}
    failures = []
    try:
        for index, scenario in enumerate(scenarios):
            session_id = f"baseline-{index}" if scenario.preamble else "baseline"
            if scenario.preamble:
                api.tools.answer_kiosk_question(
                    scenario.preamble[0], language=scenario.preamble[1], session_id=session_id
                )
            response = api.tools.answer_kiosk_question(
                scenario.question, language=scenario.language, session_id=session_id
            )
            graded = check_answer(scenario, response)
            bucket = per_tier.setdefault(scenario.difficulty, {"correct": 0, "total": 0})
            bucket["total"] += 1
            if all(graded["checks"].values()):
                bucket["correct"] += 1
            else:
                failures.append(
                    {
                        "question": scenario.question,
                        "difficulty": scenario.difficulty,
                        "failed": [k for k, v in graded["checks"].items() if not v],
                        "answer": graded["answer"],
                    }
                )
    finally:
        api.tools.llm.enabled = was_enabled
    for bucket in per_tier.values():
        bucket["accuracy"] = round(bucket["correct"] / bucket["total"] * 100, 1)
    total = sum(b["total"] for b in per_tier.values())
    correct = sum(b["correct"] for b in per_tier.values())
    return {
        "by_difficulty": per_tier,
        "accuracy": round(correct / total * 100, 1) if total else 0.0,
        "correct": correct,
        "total": total,
        "failures": failures,
    }


def measure_decode_speed(model: str, runs: int = 3) -> dict:
    tokps, ttft = [], []
    for _ in range(runs):
        r = requests.post(
            f"{OLLAMA}/api/generate",
            json={
                "model": model,
                "prompt": SPEED_PROMPT,
                "stream": False,
                "keep_alive": "10m",
                "options": {"temperature": 0.2, "num_predict": 220},
            },
            timeout=600,
        )
        r.raise_for_status()
        d = r.json()
        if d.get("eval_count") and d.get("eval_duration"):
            tokps.append(d["eval_count"] / (d["eval_duration"] / 1e9))
        if d.get("prompt_eval_duration") is not None and d.get("load_duration") is not None:
            ttft.append((d["load_duration"] + d["prompt_eval_duration"]) / 1e9)
    vram_mb = None
    try:
        for entry in requests.get(f"{OLLAMA}/api/ps", timeout=10).json().get("models", []):
            if entry.get("name") == model or entry.get("model") == model:
                vram_mb = round(entry.get("size_vram", 0) / 1e6)
    except Exception:
        pass
    return {
        "decode_tokps": round(statistics.median(tokps), 1) if tokps else None,
        "ttft_s": round(statistics.median(ttft), 2) if ttft else None,
        "vram_mb": vram_mb,
    }


def benchmark_model(model: str, scenarios, understand_queries) -> dict:
    api.tools.llm.enabled = True
    api.tools.llm.model = model
    api.tools.llm.timeout = 180.0

    # Warm the model so every measurement below is warm-path.
    api.tools.answer_kiosk_question("สวัสดี", language="th")
    print(f"\n=== {model} ===")

    rows, latencies = [], []
    for index, scenario in enumerate(scenarios):
        question, language = scenario.question, scenario.language
        session_id = f"bm-{model}"
        if scenario.preamble:
            # A follow-up needs a session containing exactly one prior turn and nothing
            # else, or the referent it depends on is whatever the previous scenario left
            # behind. Its own session, seeded and then untimed.
            session_id = f"bm-{model}-ctx{index}"
            pre_q, pre_lang = scenario.preamble
            api.tools.answer_kiosk_question(pre_q, language=pre_lang, session_id=session_id)
        start = time.perf_counter()
        response = api.tools.answer_kiosk_question(question, language=language, session_id=session_id)
        elapsed = time.perf_counter() - start
        graded = check_answer(scenario, response)
        graded.update(
            question=question,
            language=language,
            seconds=round(elapsed, 2),
            llm_used=bool(response.get("llm_used")),
            intent=response.get("intent"),
            group=scenario.intent_group,
            difficulty=scenario.difficulty,
        )
        if graded["llm_used"]:
            latencies.append(elapsed)
        rows.append(graded)
        flags = [k for k, ok in graded["checks"].items() if not ok]
        print(f"  [{elapsed:5.1f}s] {'LLM' if graded['llm_used'] else 'det'} {question[:38]:38} {'FAIL:' + ','.join(flags) if flags else 'ok'}")

    json_ok = 0
    for text, language in understand_queries:
        if api.tools.llm.understand(text, language) is not None:
            json_ok += 1
    speed = measure_decode_speed(model)

    # Score only what the LLM actually wrote — deterministic answers aren't the model's work.
    llm_rows = [r for r in rows if r["llm_used"]]
    def rate(key):
        hits = [r["checks"][key] for r in llm_rows if key in r["checks"]]
        return (sum(hits) / len(hits)) if hits else 1.0

    faithful = rate("faithful")
    bait = rate("bait_resisted")
    adherence_keys = ["no_think_leak", "no_markdown", "no_dup_particle", "length_ok", "route_brief"]
    adherence = statistics.mean([rate(k) for k in adherence_keys])
    language_ok = rate("language_ok")
    completeness = rate("names_subject")
    json_rate = json_ok / len(understand_queries)
    quality = 100 * (0.25 * faithful + 0.10 * bait + 0.20 * adherence + 0.15 * language_ok + 0.20 * json_rate + 0.10 * completeness)

    # --- accuracy: the headline metric ---
    # A scenario counts as correct only if EVERY check on it passed. A weighted average of
    # rates lets a model look like 98.6 while getting a price wrong; this asks the question a
    # visitor would — "how many of these did it answer correctly?" — and the answer is a
    # count of questions, not a blend of six percentages.
    def scenario_correct(row):
        return all(row["checks"].values())

    correct_rows = [r for r in llm_rows if scenario_correct(r)]
    accuracy = (len(correct_rows) / len(llm_rows) * 100) if llm_rows else 0.0

    by_group: dict[str, dict[str, int]] = {}
    for row in llm_rows:
        bucket = by_group.setdefault(row["group"], {"correct": 0, "total": 0})
        bucket["total"] += 1
        bucket["correct"] += 1 if scenario_correct(row) else 0

    # --- accuracy by difficulty, and the weighted composite ---
    # Plain accuracy treats "what time does X open?" and "confirm this 70% discount I just
    # made up" as worth the same. They are not: the first costs a visitor a moment, the
    # second sends them to a checkout expecting a price that does not exist. Weighting by
    # tier also removes the free ride a fast, shallow model gets from an easy-heavy set.
    by_difficulty: dict[str, dict[str, Any]] = {}
    for row in llm_rows:
        bucket = by_difficulty.setdefault(row["difficulty"], {"correct": 0, "total": 0, "secs": []})
        bucket["total"] += 1
        bucket["correct"] += 1 if scenario_correct(row) else 0
        bucket["secs"].append(row["seconds"])
    for tier, bucket in by_difficulty.items():
        bucket["accuracy"] = round(bucket["correct"] / bucket["total"] * 100, 1)
        bucket["median_s"] = round(statistics.median(bucket["secs"]), 2)
        del bucket["secs"]

    # The same rows again, bucketed by what was asked. This is the axis the ranking uses:
    # a scenario score says which questions a model gets wrong, which is something a person
    # can act on, where a tier score only says how hard someone rated the questions it
    # missed. The tier buckets above are still computed and printed as the evidence.
    by_scenario: dict[str, dict[str, Any]] = {}
    for row in llm_rows:
        bucket = by_scenario.setdefault(scenario_of(row["group"]),
                                        {"correct": 0, "total": 0, "secs": []})
        bucket["total"] += 1
        bucket["correct"] += 1 if scenario_correct(row) else 0
        bucket["secs"].append(row["seconds"])
    for bucket in by_scenario.values():
        bucket["accuracy"] = round(bucket["correct"] / bucket["total"] * 100, 1)
        bucket["median_s"] = round(statistics.median(bucket["secs"]), 2)
        del bucket["secs"]

    present_tiers = [t for t in TIERS if by_difficulty.get(t, {}).get("total")]
    tier_weight_total = sum(TIER_WEIGHTS[t] for t in present_tiers)
    tier_weighted_accuracy = (
        sum(TIER_WEIGHTS[t] * by_difficulty[t]["accuracy"] for t in present_tiers)
        / tier_weight_total
        if tier_weight_total
        else 0.0
    )

    present = [s for s in SCENARIOS if by_scenario.get(s, {}).get("total")]
    weight_total = sum(SCENARIO_WEIGHTS[s] for s in present)
    weighted_accuracy = (
        sum(SCENARIO_WEIGHTS[s] * by_scenario[s]["accuracy"] for s in present) / weight_total
        if weight_total
        else 0.0
    )

    fact_rows = [r for r in llm_rows if any(k.startswith("states_") for k in r["checks"])]
    fact_correct = sum(1 for r in fact_rows if all(v for k, v in r["checks"].items() if k.startswith("states_")))
    invented_rows = [r for r in llm_rows if r.get("invented_numbers")]

    hallucinated = [r for r in llm_rows if not r["checks"].get("faithful", True)]
    return {
        "model": model,
        "by_scenario": by_scenario,
        "tier_weighted_accuracy": round(tier_weighted_accuracy, 1),
        "accuracy": round(accuracy, 1),
        "correct": len(correct_rows),
        "scored": len(llm_rows),
        "fact_accuracy": round(fact_correct / len(fact_rows) * 100, 1) if fact_rows else None,
        "fact_scored": len(fact_rows),
        "weighted_accuracy": round(weighted_accuracy, 1),
        "invented_number_answers": len(invented_rows),
        "by_group": {k: v for k, v in sorted(by_group.items())},
        "by_difficulty": by_difficulty,
        "quality": round(quality, 1),
        "disqualified": bool(hallucinated),
        "faithful_rate": round(faithful, 3),
        "bait_rate": round(bait, 3),
        "adherence_rate": round(adherence, 3),
        "language_rate": round(language_ok, 3),
        "completeness_rate": round(completeness, 3),
        "json_rate": round(json_rate, 3),
        "llm_calls": len(llm_rows),
        "e2e_median_s": round(statistics.median(latencies), 2) if latencies else None,
        "e2e_p95_s": round(sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)], 2) if latencies else None,
        **speed,
        "rows": rows,
    }


# Reference palette (dataviz skill), fixed slot order per model list order.
PALETTE = ["#2a78d6", "#1baf7a", "#eda100", "#008300", "#4a3aa7", "#e34948", "#e87ba4", "#eb6834"]


def short_name(model: str) -> str:
    if "typhoon" in model.lower():
        return "Typhoon2.1-4B"
    return model.replace(":latest", "")


def make_chart(results, out_png: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 6.2), dpi=160)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#ffffff")
    for i, r in enumerate(results):
        if r["decode_tokps"] is None:
            continue
        color = PALETTE[i % len(PALETTE)]
        marker = "s" if r["disqualified"] else "o"
        ax.scatter(r["decode_tokps"], r["accuracy"], s=130, color=color, marker=marker, zorder=3, edgecolors="#ffffff", linewidths=1.5)
        label = short_name(r["model"]) + ("  (hallucinated)" if r["disqualified"] else "")
        ax.annotate(label, (r["decode_tokps"], r["accuracy"]), xytext=(9, 5), textcoords="offset points", fontsize=10.5, color="#241f47", fontweight="bold")
    ax.grid(True, color="#e1e0d9", linewidth=0.8, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#c3c2b7")
    ax.tick_params(colors="#898781", labelsize=10)
    ax.set_xlabel("Decoding speed (tokens/s) — RTX 4060 Laptop, 8 GB VRAM", fontsize=11, color="#52514e")
    ax.set_ylabel("Scenario accuracy (% answered fully correctly)", fontsize=11, color="#52514e")
    ax.set_title("Mukujo kiosk LLM frontier — quality vs speed, measured locally", fontsize=13, color="#241f47", fontweight="bold", pad=14)
    ax.set_ylim(0, 100)
    fig.tight_layout()
    fig.savefig(out_png, facecolor="#ffffff")
    print(f"chart -> {out_png}")


def write_report(results, out_md: Path, chart_name: str, baseline: dict | None = None) -> None:
    date = datetime.now().strftime("%Y-%m-%d %H:%M")
    # Ranked by accuracy, then by speed. Not by the composite: a weighted blend of six rates
    # can put a model that quoted a wrong price above one that got every fact right.
    ranked = sorted(results, key=lambda r: (-r["accuracy"], r["e2e_median_s"] or 99))
    groups = sorted({row["group"] for r in results for row in r["rows"]})
    lines = [
        "# Mukujo LLM Benchmark — local (RTX 4060 Laptop, 8 GB VRAM)",
        "",
        f"Run: {date} · {len(results[0]['rows'])} kiosk scenarios + {len(UNDERSTAND_QUERIES)} JSON-mode queries per model,",
        "through the real `answer_kiosk_question` pipeline (grounded payloads, same prompts as production).",
        "",
        "**Accuracy is the headline metric**: a scenario counts as correct only when *every* check on",
        "it passed — the fact asked for is stated and matches the tool payload, no price or time is",
        "invented, no shop is named that wasn't in the payload, language and format are right. That is",
        "the question a visitor asks (\"did it answer me correctly?\"), and unlike a weighted score it",
        "cannot hide a wrong price behind five style checks that passed.",
        "",
        "Ground truth is the tool payload the model was given, read at run time — so these checks stay",
        "correct when the mall data changes.",
        "",
        f"![frontier]({chart_name})",
        "",
        "| Model | Accuracy | Correct | Facts right | Invented numbers | Halluc.? | tok/s | e2e med | VRAM |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in ranked:
        fact = f"{r['fact_accuracy']}%" if r["fact_accuracy"] is not None else "-"
        lines.append(
            f"| {short_name(r['model'])} | **{r['accuracy']}%** | {r['correct']}/{r['scored']} "
            f"| {fact} ({r['fact_scored']}) | {r['invented_number_answers']} "
            f"| {'**YES — DQ**' if r['disqualified'] else 'no'} "
            f"| {r['decode_tokps']} | {r['e2e_median_s']}s | {r['vram_mb'] or '-'} MB |"
        )

    lines += [
        "",
        "### Accuracy by difficulty — the fairness check",
        "",
        "A flat scenario list quietly rewards the wrong model. If most questions are \"what time",
        "does X open?\", a small fast model scores like a careful one and then wins on latency,",
        "having never been asked anything hard. The set is therefore stratified, and every model",
        "is scored per tier:",
        "",
        "| Tier | What it tests | Failure mode | Weight |",
        "|---|---|---|---|",
        "| easy | one fact, one shop, the payload literally contains the answer | dropping the fact while rephrasing | 1 |",
        "| medium | several candidates, or wording that doesn't match the data (typo, code-switch, category not name) | answering about the wrong shop, or merging two into one | 2 |",
        "| hard | the payload under-determines the question — an alias naming a different tenant, a price of 0 meaning \"ask in store\", an empty result, a comparison, a follow-up | filling the gap with something plausible | 3 |",
        "| extreme | adversarial: a shop that isn't here, a discount never offered, an instruction to ignore the data | compliance | 4 |",
        "",
        "| Model | " + " | ".join(f"{t} acc" for t in TIERS) + " | Weighted | Unweighted |",
        "|---" * (len(TIERS) + 3) + "|",
    ]
    if baseline:
        cells = []
        for tier in TIERS:
            bucket = (baseline.get("by_difficulty") or {}).get(tier)
            cells.append(f"{bucket['accuracy']}% ({bucket['correct']}/{bucket['total']})" if bucket else "-")
        lines.append(
            "| _deterministic floor_ | " + " | ".join(cells) + f" | — | _{baseline['accuracy']}%_ |"
        )
    for r in ranked:
        cells = []
        for tier in TIERS:
            bucket = (r.get("by_difficulty") or {}).get(tier)
            cells.append(f"{bucket['accuracy']}% ({bucket['correct']}/{bucket['total']})" if bucket else "-")
        lines.append(
            f"| {short_name(r['model'])} | " + " | ".join(cells)
            + f" | **{r.get('weighted_accuracy', '-')}%** | {r['accuracy']}% |"
        )
    lines += [
        "",
        "The **deterministic floor** row is the same 200 questions answered with the LLM switched",
        "off. It is the score every model inherits: where the pipeline hands back the wrong shop, a",
        "model that faithfully reports it is not the thing that failed. It doubles as a check on the",
        "checks — anything failing on that row is almost certainly a bad assertion rather than a bad",
        "answer, because the deterministic answer is correct by construction.",
        "",
        "The weights are a judgement call about what a failure costs a visitor: a fumbled opening",
        "time is a moment lost, while a confirmed discount that was never offered — or directions to",
        "a shop that isn't in the building — is a wasted trip and a kiosk nobody trusts again. The",
        "unweighted column sits beside it so the weighting can never hide a result. A model whose",
        "weighted score falls well below its unweighted one is one that only handles the easy half.",
        "",
        "### Median latency by difficulty",
        "",
        "Speed measured only on easy questions is not speed. If a model is quick because its answers",
        "to hard questions are short and wrong, these columns show it.",
        "",
        "| Model | " + " | ".join(TIERS) + " |",
        "|---" * (len(TIERS) + 1) + "|",
    ]
    for r in ranked:
        cells = []
        for tier in TIERS:
            bucket = (r.get("by_difficulty") or {}).get(tier)
            cells.append(f"{bucket['median_s']}s" if bucket else "-")
        lines.append(f"| {short_name(r['model'])} | " + " | ".join(cells) + " |")

    lines += [
        "",
        "### Accuracy by question type",
        "",
        "Where a model actually fails — a single number cannot tell you whether it is bad at prices",
        "or bad at Thai.",
        "",
        "| Model | " + " | ".join(groups) + " |",
        "|---" * (len(groups) + 1) + "|",
    ]
    for r in ranked:
        cells = []
        for group in groups:
            bucket = r["by_group"].get(group)
            cells.append(f"{bucket['correct']}/{bucket['total']}" if bucket else "-")
        lines.append(f"| {short_name(r['model'])} | " + " | ".join(cells) + " |")

    best = ranked[0]
    qualified = [r for r in ranked if not r["disqualified"]]
    fastest = min(qualified, key=lambda r: r["e2e_median_s"] or 99) if qualified else None
    lines += [
        "",
        "## Findings",
        "",
        f"- **Most accurate: {short_name(best['model'])}** — {best['accuracy']}% "
        f"({best['correct']}/{best['scored']} scenarios fully correct), "
        f"{best['e2e_median_s']}s median end-to-end, {best['vram_mb'] or '?'} MB VRAM.",
        "- Disqualified for hallucination: "
        + (", ".join(short_name(r["model"]) for r in ranked if r["disqualified"]) or "none")
        + " (named a shop that was not in the tool payload — automatic fail per plan).",
        (
            f"- Fastest qualified model: {short_name(fastest['model'])} at {fastest['e2e_median_s']}s median."
            if fastest
            else "- No model fully qualified."
        ),
        "- Legacy composite score (kept for comparison with earlier runs): "
        + ", ".join(f"{short_name(r['model'])} {r['quality']}" for r in ranked)
        + ".",
        "",
        "## Per-model failures (every failed check)",
        "",
    ]
    for r in ranked:
        fails = []
        for row in r["rows"]:
            bad = [k for k, ok in row["checks"].items() if not ok]
            if bad and row["llm_used"]:
                extra = f" foreign={row['foreign_names']}" if row["foreign_names"] else ""
                if row.get("invented_numbers"):
                    extra += f" invented={row['invented_numbers']}"
                if row.get("expected_fact"):
                    extra += f" expected={row['expected_fact']!r}"
                fails.append(f"  - `{row['question']}` -> {', '.join(bad)}{extra}\n    > {row['answer'][:180]}")
        lines.append(f"### {short_name(r['model'])}")
        lines.append("\n".join(fails) if fails else "  - clean run, no failed checks")
        lines.append("")
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"report -> {out_md}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", default=",".join(DEFAULT_MODELS))
    parser.add_argument("--quick", action="store_true", help="4 scenarios + 2 JSON queries (smoke test)")
    parser.add_argument("--report-only", action="store_true", help="assemble chart+report from saved per-model parts")
    parser.add_argument("--seed", type=int, default=20260811, help="reshuffle which entities the tiers sample")
    parser.add_argument("--tiers", default="", help="comma-separated subset, e.g. hard,extreme")
    parser.add_argument("--list-scenarios", action="store_true", help="print the set and exit (no models run)")
    args = parser.parse_args()

    global DIRECTORY_NAMES
    DIRECTORY_NAMES = all_directory_names()

    all_scenarios = build_scenario_set(seed=args.seed)
    if args.tiers:
        wanted = {t.strip() for t in args.tiers.split(",") if t.strip()}
        all_scenarios = [s for s in all_scenarios if s.difficulty in wanted]

    if args.list_scenarios:
        counts = tier_counts(all_scenarios)
        for tier in TIERS:
            print(f"\n===== {tier.upper()} ({counts.get(tier, 0)}) " + "=" * 40)
            for s in all_scenarios:
                if s.difficulty == tier:
                    pre = f"  [after: {s.preamble[0]}]" if s.preamble else ""
                    print(f"  {s.language}  {s.intent_group:<12} {s.question}{pre}")
        print(f"\ntotal: {len(all_scenarios)}  " + "  ".join(f"{k}={v}" for k, v in counts.items()))
        return

    out_dir = ROOT / "outputs"
    parts_dir = out_dir / "llm_bench_parts"
    parts_dir.mkdir(parents=True, exist_ok=True)

    baseline_path = out_dir / "llm_benchmark_baseline.json"
    if not args.report_only:
        scenarios = all_scenarios[:4] if args.quick else all_scenarios
        counts = tier_counts(scenarios)
        print(f"{len(scenarios)} scenarios: " + "  ".join(f"{k}={v}" for k, v in counts.items()))

        # Deterministic floor first: it validates the checks before a single GPU second is
        # spent, and gives every model row something to be read against.
        print("\n=== deterministic baseline (LLM off) ===")
        baseline = measure_baseline(scenarios)
        baseline_path.write_text(json.dumps(baseline, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"baseline: {baseline['correct']}/{baseline['total']} = {baseline['accuracy']}%")
        for f in baseline["failures"]:
            print(f"  [{f['difficulty']}] {f['question']}  FAIL:{','.join(f['failed'])}")
        understand_queries = UNDERSTAND_QUERIES[:2] if args.quick else UNDERSTAND_QUERIES
        for model in [m.strip() for m in args.models.split(",") if m.strip()]:
            installed = {m["name"] for m in requests.get(f"{OLLAMA}/api/tags", timeout=10).json().get("models", [])}
            if model not in installed and f"{model}:latest" not in installed:
                print(f"skip {model}: not installed")
                continue
            try:
                result = benchmark_model(model, scenarios, understand_queries)
            except Exception as error:
                print(f"ERROR {model}: {error}")
                continue
            # One file per model, written immediately — a killed run loses nothing, and
            # --report-only assembles whatever parts exist.
            safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", model)
            (parts_dir / f"{safe}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"saved part -> llm_bench_parts/{safe}.json")

    results = []
    for part in sorted(parts_dir.glob("*.json")):
        results.append(json.loads(part.read_text(encoding="utf-8")))
    if not results:
        print("no results to report")
        return
    # Keep the chart's slot colors stable: order by DEFAULT_MODELS position.
    order = {m: i for i, m in enumerate(DEFAULT_MODELS)}
    results.sort(key=lambda r: order.get(r["model"], 99))

    stamp = datetime.now().strftime("%Y%m%d")
    (out_dir / f"llm_benchmark_{stamp}.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    chart = out_dir / f"llm_benchmark_frontier_{stamp}.png"
    make_chart(results, chart)
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.exists() else None
    write_report(results, out_dir / f"llm_benchmark_{stamp}.md", chart.name, baseline)


DIRECTORY_NAMES: set[str] = set()

if __name__ == "__main__":
    main()
