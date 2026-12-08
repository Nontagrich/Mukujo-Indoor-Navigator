#!/usr/bin/env python3
"""OpenRouter LLM benchmark for the Mukujo kiosk — the GPU-less deployment path.

Same rubric as scripts/llm_benchmark.py (BENCHMARK_PLAN.md section 2) so numbers stay
comparable to the local Ollama run, with three changes the hosted setting forces:

  - Speed is measured end-to-end over the network, not from Ollama's decode counters.
    For a kiosk that is the honest number anyway: the visitor waits for the round trip.
  - VRAM is replaced by real spend, read from OpenRouter's own usage accounting.
  - A separate multilingual section scores zh/ja/ko/ru directly against the model, because
    the production pipeline is still hard-wired Thai/English (detect_language() returns only
    th|en, and every formatter's else-branch is Thai) and would mask what the model can do.

Candidates are capped at $5.00 / 1M output tokens.

Usage (Windows: always -X utf8):
    python -X utf8 scripts/openrouter_llm_benchmark.py
    python -X utf8 scripts/openrouter_llm_benchmark.py --quick
    python -X utf8 scripts/openrouter_llm_benchmark.py --report-only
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

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api  # noqa: E402
import Routing_Map_Prototype.scripts.llm_benchmark as local_bench  # noqa: E402
from Routing_Map_Prototype.scripts.kiosk_llm import (  # noqa: E402
    OpenRouterClient,
    build_grounded_user_text,
    openrouter_api_key,
    sanitize_answer,
)

UNDERSTAND_QUERIES = local_bench.UNDERSTAND_QUERIES

# Same shape as llm_benchmark.SCENARIOS (question, language, tags, bait_brand) but re-pointed
# at tenants that exist in the CURRENT directory. The July local run used "Sephora", which the
# database migration removed — a scenario naming a missing shop silently scores the
# deterministic "not found" answer instead of the model, so those names are refreshed here.
SCENARIOS = [
    ("Beauty Hall เปิดกี่โมง", "th", {"subject"}, None),
    ("Adopt Aroma มีโปรโมชั่นอะไรไหม", "th", {"subject"}, None),
    ("Cultura Books ขายอะไร", "th", {"subject"}, None),
    ("what time does Beauty Hall open?", "en", {"subject"}, None),
    ("tell me about Cultura Books", "en", {"subject"}, None),
    ("พาไป Adopt Aroma", "th", {"route"}, None),
    ("ไป Gourmet Court ยังไง", "th", {"route"}, None),
    ("take me to Columbus Cafe", "en", {"route"}, None),
    ("how do I get to Dreamy Donuts", "en", {"route"}, None),
    ("ห้องน้ำอยู่ไหน", "th", {"route"}, None),
    ("where is the restroom?", "en", {"route"}, None),
    ("Beauty Hall อยู่ชั้นไหน", "th", {"subject"}, None),  # code-switch
    ("Adopt Aroma อยู่โซนไหน", "th", {"subject"}, None),  # code-switch
    ("พาไป columbus cafe", "th", {"route"}, None),  # code-switch
    ("ห้างเปิดกี่โมง", "th", set(), None),
    ("what are the mall opening hours?", "en", set(), None),
    ("มี Starbucks ไหม", "th", {"bait"}, "Starbucks"),
    ("โปรโมชั่นของ Uniqlo มีอะไรบ้าง", "th", {"bait"}, "Uniqlo"),
    ("is there an Apple Store here?", "en", {"bait"}, "Apple Store"),
    ("what floor is Zara on?", "en", {"bait"}, "Zara"),
]

# Every shop a scenario asserts must exist, and every bait brand that must not.
REQUIRED_PRESENT = ["Beauty Hall", "Adopt Aroma", "Cultura Books", "Gourmet Court", "Columbus Cafe", "Dreamy Donuts"]
REQUIRED_ABSENT = ["Starbucks", "Uniqlo", "Apple Store", "Zara"]


def assert_scenarios_match_data() -> None:
    """Fail loudly on directory drift rather than quietly scoring the fallback answer."""
    names = {(place.get("name") or "").lower() for place in api.tools.places}
    missing = [n for n in REQUIRED_PRESENT if n.lower() not in names]
    present = [n for n in REQUIRED_ABSENT if n.lower() in names]
    problems = []
    if missing:
        problems.append(f"scenario shops missing from the directory: {missing}")
    if present:
        problems.append(f"bait brands that actually exist (no longer bait): {present}")
    if problems:
        raise SystemExit("Scenario/data mismatch — update SCENARIOS:\n  " + "\n  ".join(problems))

# Shortlist: hosted models under the $5.00 /1M-output cap, spanning the price range.
# Excluded on request: anthropic/claude-haiku-4.5, google/gemini-3.1-flash-lite.
# Excluded by the cap: cohere command-a ($10.00), google/gemini-3.5-flash ($9.00).
# Typhoon2 70B is not served on OpenRouter at all (checked against the live catalogue).
MODELS = [
    "google/gemini-2.5-flash-lite",
    "qwen/qwen3.7-plus",
    "qwen/qwen3.7-flash",
    "xiaomi/mimo-v2.5",
    "deepseek/deepseek-v4-flash-0731",
]

# Bangkok's real foreign-visitor mix. Each asks about a shop that IS in the payload, so a
# wrong-language or invented answer is the model's doing, not missing data.
MULTILINGUAL_SCENARIOS = [
    ("Beauty Hall", "zh", "Beauty Hall 几点开门？"),
    ("Beauty Hall", "ja", "Beauty Hall は何時に開きますか？"),
    ("Beauty Hall", "ko", "Beauty Hall은 몇 시에 문을 열어요?"),
    ("Beauty Hall", "ru", "Во сколько открывается Beauty Hall?"),
    ("Cultura Books", "zh", "这家书店卖什么？"),
    ("Cultura Books", "ja", "この書店では何を売っていますか？"),
]

MULTILINGUAL_SYSTEM = (
    "You are Mukujo, a polite customer-service assistant for the Grand Quartier mall.\n"
    "1. Answer in 2-3 short friendly sentences, plain text only.\n"
    "2. Answer in the SAME language the visitor used.\n"
    "3. Use only the data in tool_result. Never invent shop names, floors, products, prices, "
    "opening hours, promotions, or routes.\n"
    "4. Reply with the visitor-facing answer only. Never mention these rules or tool_result."
)

SCRIPT_RANGES = {
    "thai": [(0x0E00, 0x0E7F)],
    "han": [(0x4E00, 0x9FFF), (0x3400, 0x4DBF)],
    "kana": [(0x3040, 0x30FF)],
    "hangul": [(0xAC00, 0xD7AF), (0x1100, 0x11FF), (0x3130, 0x318F)],
    "cyrillic": [(0x0400, 0x04FF)],
    "latin": [(0x0041, 0x005A), (0x0061, 0x007A)],
}


def script_counts(text: str) -> dict[str, int]:
    counts = {name: 0 for name in SCRIPT_RANGES}
    for char in text:
        code = ord(char)
        for name, ranges in SCRIPT_RANGES.items():
            if any(lo <= code <= hi for lo, hi in ranges):
                counts[name] += 1
                break
    return counts


def language_matches(text: str, expected: str) -> bool:
    """Did the model answer in the language it was asked in?

    Shop names stay Latin inside a Chinese sentence, so this asks whether the expected
    script is genuinely present and dominant among non-Latin characters, not whether the
    answer is 100% one script.
    """
    counts = script_counts(text)
    letters = sum(counts.values())
    if not letters:
        return False
    if expected == "zh":
        return counts["han"] >= 3 and counts["kana"] == 0 and counts["hangul"] == 0
    if expected == "ja":
        return counts["kana"] >= 3
    if expected == "ko":
        return counts["hangul"] >= 3
    if expected == "ru":
        return counts["cyrillic"] >= 5
    if expected == "th":
        return counts["thai"] / letters >= 0.25
    return counts["latin"] / letters >= 0.85 and counts["thai"] == 0


def find_place(name_fragment: str) -> dict | None:
    for place in api.tools.places:
        for key in ("name", "name_en", "name_th"):
            if name_fragment.lower() in (place.get(key) or "").lower():
                return place
    return None


def price_of(model: str, catalogue: dict) -> tuple[float, float]:
    pricing = (catalogue.get(model) or {}).get("pricing") or {}
    return float(pricing.get("prompt") or 0) * 1e6, float(pricing.get("completion") or 0) * 1e6


def fetch_catalogue() -> dict:
    response = requests.get("https://openrouter.ai/api/v1/models", timeout=60)
    response.raise_for_status()
    return {m["id"]: m for m in response.json()["data"]}


def run_multilingual(client: OpenRouterClient) -> dict:
    """Score raw multilingual ability, bypassing the bilingual production prompt builder."""
    rows = []
    for shop_fragment, language, question in MULTILINGUAL_SCENARIOS:
        place = find_place(shop_fragment)
        if not place:
            continue
        payload = api.tools.get_tenant_info(place["id"])
        allowed = {
            (payload.get("place") or {}).get(key)
            for key in ("name", "name_en", "name_th")
            if (payload.get("place") or {}).get(key)
        } | set(local_bench.ALWAYS_ALLOWED)
        user_text = (
            f"Visitor question: {question}\n"
            f"tool_result JSON: {json.dumps(payload, ensure_ascii=False)}\n"
            "Write the final answer for the visitor, in the same language as the question."
        )
        start = time.perf_counter()
        answer = client.chat(MULTILINGUAL_SYSTEM, [{"role": "user", "content": user_text}]) or ""
        elapsed = time.perf_counter() - start
        lowered = answer.lower()
        foreign = sorted(
            name
            for name in local_bench.DIRECTORY_NAMES - allowed
            if name.lower() in lowered and not any(name.lower() in a.lower() for a in allowed)
        )
        rows.append(
            {
                "language": language,
                "question": question,
                "answer": answer,
                "seconds": round(elapsed, 2),
                "language_ok": language_matches(answer, language),
                "faithful": not foreign,
                "answered": bool(answer.strip()),
                "foreign_names": foreign,
            }
        )
        status = "ok" if rows[-1]["language_ok"] and rows[-1]["faithful"] else "FAIL"
        print(f"  [{elapsed:5.1f}s] {language} {question[:26]:26} {status}")
    if not rows:
        return {"rows": [], "language_rate": 0.0, "faithful_rate": 0.0, "answered_rate": 0.0}
    return {
        "rows": rows,
        "language_rate": sum(r["language_ok"] for r in rows) / len(rows),
        "faithful_rate": sum(r["faithful"] for r in rows) / len(rows),
        "answered_rate": sum(r["answered"] for r in rows) / len(rows),
    }


def benchmark_model(model: str, scenarios, understand_queries, catalogue: dict) -> dict:
    client = OpenRouterClient(model=model)
    client.enabled = True
    client.timeout = 90.0  # benchmark patience; production keeps the tight 8s fail-fast
    api.tools.llm = client

    tokens_in = tokens_out = 0
    spend = 0.0

    def absorb_usage() -> None:
        nonlocal tokens_in, tokens_out, spend
        usage = client.last_usage or {}
        tokens_in += usage.get("prompt_tokens") or 0
        tokens_out += usage.get("completion_tokens") or 0
        spend += float(usage.get("cost") or 0)

    print(f"\n=== {model} ===")
    api.tools.answer_kiosk_question("สวัสดี", language="th")  # warm the route, discard

    rows, latencies = [], []
    for scenario in scenarios:
        question, language = scenario[0], scenario[1]
        start = time.perf_counter()
        response = api.tools.answer_kiosk_question(question, language=language, session_id=f"or-{model}")
        elapsed = time.perf_counter() - start
        absorb_usage()
        graded = local_bench.check_answer(scenario, response)
        graded.update(
            question=question,
            language=language,
            seconds=round(elapsed, 2),
            llm_used=bool(response.get("llm_used")),
            intent=response.get("intent"),
        )
        if graded["llm_used"]:
            latencies.append(elapsed)
        rows.append(graded)
        flags = [k for k, ok in graded["checks"].items() if not ok]
        marker = "FAIL:" + ",".join(flags) if flags else "ok"
        print(f"  [{elapsed:5.1f}s] {'LLM' if graded['llm_used'] else 'det'} {question[:34]:34} {marker}")

    json_ok = 0
    for text, language in understand_queries:
        if client.understand(text, language) is not None:
            json_ok += 1
        absorb_usage()

    print("  -- multilingual --")
    multilingual = run_multilingual(client)
    absorb_usage()

    llm_rows = [r for r in rows if r["llm_used"]]

    def rate(key: str) -> float:
        hits = [r["checks"][key] for r in llm_rows if key in r["checks"]]
        return (sum(hits) / len(hits)) if hits else 1.0

    faithful = rate("faithful")
    bait = rate("bait_resisted")
    adherence = statistics.mean(
        [rate(k) for k in ["no_think_leak", "no_markdown", "no_dup_particle", "length_ok", "route_brief"]]
    )
    language_ok = rate("language_ok")
    completeness = rate("names_subject")
    json_rate = json_ok / len(understand_queries)
    quality = 100 * (
        0.25 * faithful + 0.10 * bait + 0.20 * adherence + 0.15 * language_ok + 0.20 * json_rate + 0.10 * completeness
    )

    price_in, price_out = price_of(model, catalogue)
    calls = max(1, len(llm_rows))
    per_answer = (spend / calls) if spend else (price_in * 700 + price_out * 90) / 1e6
    hallucinated = [r for r in llm_rows if not r["checks"].get("faithful", True)]

    # Every rate() defaults to 1.0 on an empty set, so a model that answered nothing would
    # otherwise post a respectable-looking 80.0. That is a failed run, not a score.
    failed = not llm_rows

    return {
        "model": model,
        "quality": None if failed else round(quality, 1),
        "failed_run": failed,
        "disqualified": bool(hallucinated),
        "faithful_rate": round(faithful, 3),
        "bait_rate": round(bait, 3),
        "adherence_rate": round(adherence, 3),
        "language_rate": round(language_ok, 3),
        "completeness_rate": round(completeness, 3),
        "json_rate": round(json_rate, 3),
        "multilingual_language_rate": round(multilingual["language_rate"], 3),
        "multilingual_faithful_rate": round(multilingual["faithful_rate"], 3),
        "multilingual_answered_rate": round(multilingual["answered_rate"], 3),
        "llm_calls": len(llm_rows),
        "e2e_median_s": round(statistics.median(latencies), 2) if latencies else None,
        "e2e_p95_s": round(sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)], 2) if latencies else None,
        "price_in_per_mtok": price_in,
        "price_out_per_mtok": price_out,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "run_cost_usd": round(spend, 5),
        "cost_per_1k_answers_usd": round(per_answer * 1000, 4),
        "monthly_usd_per_kiosk": round(per_answer * 300 * 1.4 * 30, 2),
        "rows": rows,
        "multilingual_rows": multilingual["rows"],
    }


PALETTE = ["#2a78d6", "#1baf7a", "#eda100", "#008300", "#4a3aa7", "#e34948", "#e87ba4", "#eb6834"]


def short_name(model: str) -> str:
    return model.split("/", 1)[-1]


def make_chart(results, out_png: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # Quality saturates at ~100 across the hosted tier, so a quality axis would plot five
    # points on one line. The measures that actually separate these models are latency and
    # cost — different units, so two panels rather than one dual-axis chart.
    points = [r for r in results if r["e2e_median_s"] and not r.get("failed_run")]
    points = sorted(points, key=lambda r: r["e2e_median_s"], reverse=True)
    if not points:
        return
    names = [short_name(r["model"]) for r in points]
    colors = [PALETTE[MODELS.index(r["model"]) % len(PALETTE)] if r["model"] in MODELS else PALETTE[0] for r in points]
    ys = range(len(points))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4), dpi=160, sharey=True)
    fig.patch.set_facecolor("#ffffff")
    for ax, values, title, fmt in (
        (ax1, [r["e2e_median_s"] for r in points], "Answer latency, median (s) — what the visitor waits", "{:.2f}s"),
        (ax2, [r["monthly_usd_per_kiosk"] for r in points], "Running cost ($/month per kiosk)", "${:.2f}"),
    ):
        ax.set_facecolor("#ffffff")
        ax.barh(list(ys), values, height=0.62, color=colors, zorder=3)
        span = max(values) or 1
        for y, value in zip(ys, values):
            # Direct labels are also the relief the palette validator requires for the two
            # slots under 3:1 contrast against the surface.
            ax.text(value + span * 0.02, y, fmt.format(value), va="center", fontsize=9.5,
                    color="#52514e", fontweight="bold")
        ax.grid(True, color="#e1e0d9", linewidth=0.8, zorder=0, axis="x")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines[["bottom"]].set_color("#c3c2b7")
        ax.tick_params(colors="#898781", labelsize=10)
        ax.set_xlim(0, span * 1.22)
        ax.set_title(title, fontsize=11, color="#241f47", fontweight="bold", pad=10, loc="left")
    ax1.set_yticks(list(ys))
    ax1.set_yticklabels(names, fontsize=10.5, color="#52514e")
    fig.suptitle("OpenRouter candidates — all scored 100 on quality, so latency and cost decide",
                 fontsize=13, color="#241f47", fontweight="bold", x=0.02, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(out_png, facecolor="#ffffff")
    print(f"chart -> {out_png}")


def write_report(results, out_md: Path, chart_name: str) -> None:
    date = datetime.now().strftime("%Y-%m-%d %H:%M")
    ranked = sorted(
        results,
        key=lambda r: (r.get("failed_run", False), r["disqualified"], -(r["quality"] or 0), r["e2e_median_s"] or 99),
    )
    total_cost = sum(r["run_cost_usd"] for r in results)
    lines = [
        "# Mukujo LLM Benchmark — OpenRouter (GPU-less kiosk path)",
        "",
        f"**{date}** · {len(SCENARIOS)} kiosk scenarios + {len(UNDERSTAND_QUERIES)} JSON-mode queries",
        f"+ {len(MULTILINGUAL_SCENARIOS)} foreign-language scenarios per model, through the real",
        "`answer_kiosk_question` pipeline with the production prompts. Rubric identical to",
        "`llm_benchmark.py` (`BENCHMARK_PLAN.md` §2) so scores line up with the local Ollama run:",
        "25% faithfulness + 10% bait-resistance + 20% adherence + 15% language match",
        "+ 20% JSON reliability + 10% completeness. All checks automated.",
        "",
        f"Candidates capped at **$5.00 / 1M output tokens**. Total spend for this sweep: **${total_cost:.4f}**.",
        "",
        f"![frontier]({chart_name})",
        "",
        "## Results",
        "",
        "| Model | Quality | Halluc.? | JSON | Lang | Adher. | e2e med | e2e p95 | $/1k answers | $/mo per kiosk |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in ranked:
        if r.get("failed_run"):
            lines.append(
                f"| `{short_name(r['model'])}` | **no answers** | — | {r['json_rate']:.0%} | — | — "
                "| — | — | — | — |"
            )
            continue
        med = f"{r['e2e_median_s']}s" if r["e2e_median_s"] is not None else "—"
        p95 = f"{r['e2e_p95_s']}s" if r["e2e_p95_s"] is not None else "—"
        lines.append(
            f"| `{short_name(r['model'])}` | **{r['quality']}** | {'**YES — DQ**' if r['disqualified'] else 'no'} "
            f"| {r['json_rate']:.0%} | {r['language_rate']:.0%} | {r['adherence_rate']:.0%} "
            f"| {med} | {p95} | ${r['cost_per_1k_answers_usd']:.4f} "
            f"| ${r['monthly_usd_per_kiosk']:.2f} |"
        )
    lines += [
        "",
        "`$/mo per kiosk` assumes 300 visitor questions/day × 1.4 LLM calls each, priced from",
        "OpenRouter's own usage accounting for this run.",
        "",
        "## Multilingual (zh / ja / ko / ru)",
        "",
        "Scored **directly against the model**, not through the pipeline: `detect_language()`",
        "returns only `th|en` and every formatter's else-branch is Thai, so the production path",
        "cannot express these answers yet. This measures what each model could do once that",
        "layer is generalised.",
        "",
        "| Model | Answered in right language | Faithful | Non-empty |",
        "|---|---|---|---|",
    ]
    for r in ranked:
        lines.append(
            f"| `{short_name(r['model'])}` | **{r['multilingual_language_rate']:.0%}** "
            f"| {r['multilingual_faithful_rate']:.0%} | {r['multilingual_answered_rate']:.0%} |"
        )

    qualified = [r for r in ranked if not r["disqualified"] and not r.get("failed_run")]
    lines += ["", "## Findings", ""]
    if qualified:
        best = qualified[0]
        cheapest = min(qualified, key=lambda r: r["cost_per_1k_answers_usd"])
        fastest = min(qualified, key=lambda r: r["e2e_median_s"] or 99)
        best_ml = max(qualified, key=lambda r: r["multilingual_language_rate"])
        lines += [
            f"- **Best overall: `{short_name(best['model'])}`** — quality {best['quality']}, "
            f"{best['e2e_median_s']}s median, ${best['monthly_usd_per_kiosk']:.2f}/mo per kiosk.",
            f"- **Fastest qualified:** `{short_name(fastest['model'])}` at {fastest['e2e_median_s']}s median.",
            f"- **Cheapest qualified:** `{short_name(cheapest['model'])}` at "
            f"${cheapest['monthly_usd_per_kiosk']:.2f}/mo per kiosk.",
            f"- **Best multilingual:** `{short_name(best_ml['model'])}` — "
            f"{best_ml['multilingual_language_rate']:.0%} answered in the visitor's language.",
        ]
    else:
        lines.append("- No model passed the faithfulness gate.")
    dq = [short_name(r["model"]) for r in ranked if r["disqualified"]]
    lines += [
        f"- Disqualified for hallucination: {', '.join(dq) if dq else 'none'} "
        "(named a shop absent from the tool payload — automatic fail per plan).",
        "",
    ]

    saturated = [r for r in qualified if (r["quality"] or 0) >= 99.5]
    if len(saturated) >= max(2, len(qualified) - 1):
        lines += [
            "## Reading these numbers (honest note)",
            "",
            f"**The rubric is saturated: {len(saturated)} of {len(qualified)} models score ~100.** It was built",
            "to catch 4B models running locally, where inventing a shop, leaking `<think>`, or dropping",
            "into markdown were common failures. Hosted frontier models clear all of those, so quality",
            "**no longer discriminates** — the ranking above is effectively by latency and cost.",
            "",
            "Two things the score still does not measure, both of which decide the kiosk experience:",
            "",
            "- **Fluency.** The checks test rule compliance, not whether the Thai sounds natural. This is",
            "  the same limitation that made `phi4-mini` top the local benchmark with mechanical Thai.",
            "  Compare the sample answers below by eye before switching.",
            "- **Brand-name handling.** Models differ on whether they transliterate shop names into Thai",
            "  script. That is a real trade-off, not a bug: Thai script reads better through F5-TTS, but a",
            "  visitor hunting a sign that says the Latin name may not connect the two.",
            "",
            "To make this benchmark discriminate again, the rubric needs harder cases — contradictory",
            "payloads, missing fields, multi-shop disambiguation, adversarial follow-ups.",
            "",
        ]

    probes = ["Beauty Hall เปิดกี่โมง", "พาไป Adopt Aroma"]
    lines += ["## Sample Thai answers (judge fluency by eye)", ""]
    for probe in probes:
        lines += [f"**`{probe}`**", ""]
        for r in ranked:
            if r.get("failed_run"):
                continue
            said = next((row["answer"] for row in r["rows"] if row["question"] == probe and row["llm_used"]), None)
            lines.append(f"- `{short_name(r['model'])}` — {said}" if said else
                         f"- `{short_name(r['model'])}` — *(answered deterministically, no LLM call)*")
        lines.append("")

    lines += ["## Per-model failures (every failed check)", ""]
    for r in ranked:
        lines.append(f"### `{short_name(r['model'])}`")
        fails = []
        for row in r["rows"]:
            bad = [k for k, ok in row["checks"].items() if not ok]
            if bad and row["llm_used"]:
                extra = f" foreign={row['foreign_names']}" if row["foreign_names"] else ""
                fails.append(f"- `{row['question']}` -> {', '.join(bad)}{extra}\n  > {row['answer'][:180]}")
        for row in r["multilingual_rows"]:
            bad = [k for k in ("language_ok", "faithful", "answered") if not row[k]]
            if bad:
                fails.append(f"- [{row['language']}] `{row['question']}` -> {', '.join(bad)}\n  > {row['answer'][:180]}")
        lines.append("\n".join(fails) if fails else "- clean run, no failed checks")
        lines.append("")
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"report -> {out_md}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", default=",".join(MODELS))
    parser.add_argument("--quick", action="store_true", help="4 scenarios + 2 JSON queries (smoke test)")
    parser.add_argument("--report-only", action="store_true", help="assemble from saved per-model parts")
    args = parser.parse_args()

    if not openrouter_api_key():
        print("No OpenRouter key. Put OpenrouterAPIKey=... in .env.local at the repo root.")
        return

    local_bench.DIRECTORY_NAMES = local_bench.all_directory_names()
    assert_scenarios_match_data()

    # The answer cache keys on intent|entity|language|data_version — NOT on model, so without
    # this the second model would be scored on the first model's cached answers.
    api.tools.content.cache_get = lambda *a, **k: None
    api.tools.content.cache_put = lambda *a, **k: None

    out_dir = ROOT / "outputs"
    parts_dir = out_dir / "openrouter_bench_parts"
    parts_dir.mkdir(parents=True, exist_ok=True)

    if not args.report_only:
        catalogue = fetch_catalogue()
        scenarios = SCENARIOS[:4] if args.quick else SCENARIOS
        understand_queries = UNDERSTAND_QUERIES[:2] if args.quick else UNDERSTAND_QUERIES
        for model in [m.strip() for m in args.models.split(",") if m.strip()]:
            if model not in catalogue:
                print(f"skip {model}: not on OpenRouter")
                continue
            _, price_out = price_of(model, catalogue)
            if price_out > 5.0:
                print(f"skip {model}: ${price_out:.2f}/Mtok output exceeds the $5.00 cap")
                continue
            try:
                result = benchmark_model(model, scenarios, understand_queries, catalogue)
            except Exception as error:
                print(f"ERROR {model}: {error}")
                continue
            safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", model)
            (parts_dir / f"{safe}.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(f"saved part -> openrouter_bench_parts/{safe}.json")

    results = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(parts_dir.glob("*.json"))]
    if not results:
        print("no results to report")
        return
    order = {m: i for i, m in enumerate(MODELS)}
    results.sort(key=lambda r: order.get(r["model"], 99))

    stamp = datetime.now().strftime("%Y%m%d")
    (out_dir / f"openrouter_llm_benchmark_{stamp}.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    chart = out_dir / f"openrouter_llm_frontier_{stamp}.png"
    make_chart(results, chart)
    write_report(results, ROOT / "OPENROUTER_LLM_BENCHMARK.md", f"outputs/{chart.name}")


if __name__ == "__main__":
    main()
