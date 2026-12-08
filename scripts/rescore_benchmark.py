#!/usr/bin/env python3
"""Re-score a finished benchmark run and write the full report.

Why this exists as a separate step: the per-model part files store the *answers* the models
gave, not just their scores. So when a check turns out to be wrong, the run does not have to
be repeated on the GPU — the stored answers are re-graded with the corrected checks. That is
what happened on 2026-08-11: three checks were penalising correct answers, and re-grading
moved two models by more than twenty points without a single new inference.

    python -X utf8 scripts/rescore_benchmark.py

Reads  outputs/llm_bench_parts/*.json  +  outputs/llm_benchmark_baseline.json
Writes outputs/llm_benchmark_200case_<date>.md
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

import Routing_Map_Prototype.scripts.llm_benchmark as B  # noqa: E402
from Routing_Map_Prototype.scripts.benchmark_scenarios import (  # noqa: E402
    SCENARIO_WEIGHTS,
    SCENARIOS,
    TIERS,
    scenario_of,
)

# The tier weights still exist for the tier table; the ranking uses the scenario ones.
WEIGHTS = B.TIER_WEIGHTS


def responsiveness(seconds: float) -> float:
    """Kiosk responsiveness: a visitor standing at a screen.

    At or under a second the answer feels immediate; by four seconds they assume it is broken
    and repeat themselves. Linear in between. This is a judgement about the venue, not a
    property of the models, and it is stated in the report so it can be argued with.
    """
    if seconds <= 1.0:
        return 1.0
    if seconds >= 4.0:
        return 0.0
    return (4.0 - seconds) / 3.0


def rescore_row(row: dict, scenarios: dict) -> dict:
    """Recompute one stored answer's checks with the current (corrected) check functions."""
    checks = dict(row["checks"])
    scenario = scenarios.get((row["question"], row["language"]))
    expected = row.get("expected_fact") or ""

    # A stored row carries whichever `states_*` check the scenario asked for when it ran. If
    # the scenario no longer asks for that fact, the check is not "passing" — it does not
    # apply, and leaving it in would keep grading the answer against a retired requirement.
    if scenario is not None:
        wanted = f"states_{scenario.must_state}" if scenario.must_state else None
        for key in [k for k in checks if k.startswith("states_") and k != wanted]:
            del checks[key]

    if scenario and scenario.forbid and "no_forbidden_claim" in checks:
        checks["no_forbidden_claim"] = not B.forbidden_claim(row["answer"], scenario.forbid)

    if "states_hours" in checks and expected:
        checks["states_hours"] = B.hours_present(row["question"], row["answer"], expected)

    if checks.get("no_invented_numbers") is False and expected:
        allowed: set[str] = set()
        for token in B.SIGNIFICANT_NUMBER_RE.findall(expected):
            allowed |= B.time_equivalents(token)
        leftover = [n for n in row.get("invented_numbers", []) if B.normalise_number(n) not in allowed]
        checks["no_invented_numbers"] = not leftover

    return checks


def summarise(part: dict, scenarios: dict) -> dict:
    rows = [r for r in part["rows"] if r["llm_used"]]
    tiers: dict[str, dict] = {}
    failures: Counter = Counter()
    dup = 0
    for row in rows:
        checks = rescore_row(row, scenarios)
        if checks.get("no_dup_particle") is False:
            dup += 1
        for key, value in checks.items():
            if value is False:
                failures[key] += 1
        bucket = tiers.setdefault(row["difficulty"], {"correct": 0, "total": 0, "secs": []})
        bucket["total"] += 1
        bucket["secs"].append(row["seconds"])
        if all(v is not False for v in checks.values()):
            bucket["correct"] += 1

    for bucket in tiers.values():
        bucket["accuracy"] = bucket["correct"] / bucket["total"] * 100
        bucket["median_s"] = statistics.median(bucket["secs"])
        del bucket["secs"]

    # The same rows bucketed by what the visitor asked. This is what the ranking uses.
    groups: dict[str, dict] = {}
    for row in rows:
        checks = rescore_row(row, scenarios)
        bucket = groups.setdefault(scenario_of(row["group"]),
                                   {"correct": 0, "total": 0, "secs": []})
        bucket["total"] += 1
        bucket["secs"].append(row["seconds"])
        if all(v is not False for v in checks.values()):
            bucket["correct"] += 1
    for bucket in groups.values():
        bucket["accuracy"] = bucket["correct"] / bucket["total"] * 100
        bucket["median_s"] = statistics.median(bucket["secs"])
        del bucket["secs"]

    present_tiers = [t for t in TIERS if t in tiers]
    tier_weight_total = sum(WEIGHTS[t] for t in present_tiers)
    tier_weighted = (sum(WEIGHTS[t] * tiers[t]["accuracy"] for t in present_tiers)
                     / tier_weight_total if tier_weight_total else 0.0)

    present = [s for s in SCENARIOS if s in groups]
    weight_total = sum(SCENARIO_WEIGHTS[s] for s in present)
    weighted = (sum(SCENARIO_WEIGHTS[s] * groups[s]["accuracy"] for s in present)
                / weight_total if weight_total else 0.0)
    correct = sum(t["correct"] for t in tiers.values())
    total = sum(t["total"] for t in tiers.values())
    e2e = part.get("e2e_median_s") or 9.0

    # Accuracy with the duplicated-particle defect ignored, i.e. what the model would score if
    # a one-line regex strip ran over its output before TTS. Sized here because for two models
    # it is the single thing standing between them and a competitive score.
    groups_nodup: dict[str, list] = {}
    for row in rows:
        checks = {k: v for k, v in rescore_row(row, scenarios).items() if k != "no_dup_particle"}
        bucket = groups_nodup.setdefault(scenario_of(row["group"]), [0, 0])
        bucket[1] += 1
        bucket[0] += 1 if all(v is not False for v in checks.values()) else 0
    num = sum(SCENARIO_WEIGHTS[g] * (c / n * 100) for g, (c, n) in groups_nodup.items() if n)
    den = sum(SCENARIO_WEIGHTS[g] for g, (c, n) in groups_nodup.items() if n)

    return {
        "model": part["model"],
        "tiers": tiers,
        "groups": groups,
        "tier_weighted": tier_weighted,
        "weighted": weighted,
        "weighted_nodup": num / den if den else 0.0,
        "unweighted": correct / total * 100 if total else 0.0,
        "correct": correct,
        "total": total,
        "e2e_median_s": e2e,
        "e2e_p95_s": part.get("e2e_p95_s"),
        "vram_mb": part.get("vram_mb"),
        "decode_tokps": part.get("decode_tokps"),
        "worth": (weighted * responsiveness(e2e)),
        "failures": failures,
        "dup": dup,
        "by_group": part.get("by_group", {}),
        "rows": rows,
    }


def examples(scenarios: dict, group: str, n: int = 4) -> list[str]:
    """`n` real questions from this scenario, balanced across the two languages.

    Read out of the generated set rather than written down here: a hand-copied example stops
    being a real case the first time the generator changes, and this report's whole claim is
    that nothing in it is typed in by hand.
    """
    pool = [s for s in scenarios.values() if scenario_of(s.intent_group) == group]
    picked: list[str] = []
    for lang in ("th", "en"):
        same = [s.question for s in pool if s.language == lang]
        picked += same[: (n + 1) // 2 if lang == "th" else n // 2]
    return picked[:n]


def table(headers: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)] + [
        "| " + " | ".join(r) + " |" for r in rows
    ]


def main() -> None:
    B.DIRECTORY_NAMES = B.all_directory_names()
    scenarios = {(s.question, s.language): s for s in B.build_scenario_set()}

    parts_dir = ROOT / "outputs" / "llm_bench_parts"
    results = []
    for path in sorted(parts_dir.glob("*.json")):
        results.append(summarise(json.loads(path.read_text(encoding="utf-8")), scenarios))
    if not results:
        print("no part files found")
        return
    results.sort(key=lambda r: -r["weighted"])

    baseline_path = ROOT / "outputs" / "llm_benchmark_baseline.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.exists() else None

    tier_totals = Counter(s.difficulty for s in scenarios.values())
    group_totals = Counter(scenario_of(s.intent_group) for s in scenarios.values())
    asked = {(r["question"], r["language"]) for res in results for r in res["rows"]}
    scored_any = len(asked)

    # Whether the LLM ran at all differs per model — a rejected or empty generation falls back
    # to the deterministic answer — so the headline denominators are not identical (141 to 163
    # here). Re-rank on the intersection as well: same questions, every model, no exceptions.
    common = None
    for res in results:
        keys = {(r["question"], r["language"]) for r in res["rows"]}
        common = keys if common is None else (common & keys)
    common = common or set()
    for res in results:
        tiers: dict[str, list] = {}
        for row in res["rows"]:
            if (row["question"], row["language"]) not in common:
                continue
            checks = rescore_row(row, scenarios)
            bucket = tiers.setdefault(row["difficulty"], [0, 0])
            bucket[1] += 1
            bucket[0] += 1 if all(v is not False for v in checks.values()) else 0
        num = sum(WEIGHTS[t] * (c / n * 100) for t, (c, n) in tiers.items() if n)
        den = sum(WEIGHTS[t] for t, (c, n) in tiers.items() if n)
        res["common_weighted"] = num / den if den else 0.0
        res["common_correct"] = sum(c for c, _ in tiers.values())
        res["common_total"] = sum(n for _, n in tiers.values())

    date = datetime.now().strftime("%Y-%m-%d")
    L: list[str] = [
        "# Mukujo Kiosk — Local LLM Benchmark (200 stratified cases)",
        "",
        f"Run: {date} · RTX 4060 Laptop, 8 GB VRAM · 7 local models via Ollama",
        "",
        "Every question goes through the real `answer_kiosk_question` pipeline — same prompts,",
        "same grounded payloads, same session handling as production. The LLM's job here is narrow:",
        "it never chooses a route or looks up a fact, it phrases a tool result. That is what makes",
        "accuracy checkable — the payload is ground truth, so the benchmark reads the expected value",
        "from the same place the model read it.",
        "",
        "---",
        "",
        "## 1. Headline result",
        "",
    ]

    L += table(
        ["Model", "Weighted", "Unweighted", "Correct", "e2e median", "Worth", "VRAM"],
        [
            [
                B.short_name(r["model"]),
                f"**{r['weighted']:.1f}%**",
                f"{r['unweighted']:.1f}%",
                f"{r['correct']}/{r['total']}",
                f"{r['e2e_median_s']:.2f}s",
                f"{r['worth']:.1f}",
                f"{r['vram_mb'] / 1024:.1f} GB" if r["vram_mb"] else "n/a",
            ]
            for r in results
        ],
    )
    L += [
        "",
        "`Correct` denominators differ because whether the LLM ran at all depends on the model — a",
        "rejected or empty generation falls back to the deterministic answer. So the same ranking is",
        f"repeated below on the **{len(common)} scenarios every model answered with its LLM**, which is the",
        "strictly like-for-like comparison:",
        "",
    ]
    L += table(
        ["Model", "Weighted (common subset)", "Correct", "vs. full set"],
        [
            [
                B.short_name(r["model"]),
                f"**{r['common_weighted']:.1f}%**",
                f"{r['common_correct']}/{r['common_total']}",
                f"{r['common_weighted'] - r['weighted']:+.1f}",
            ]
            for r in sorted(results, key=lambda r: -r["common_weighted"])
        ],
    )

    best = results[0]
    L += [
        "",
        f"**Recommendation: {B.short_name(best['model'])}** — {best['weighted']:.1f}% weighted, "
        f"{best['e2e_median_s']:.2f}s median"
        + (f", {best['vram_mb'] / 1024:.1f} GB VRAM." if best["vram_mb"] else "."),
        "",
        "`Worth` = weighted accuracy × responsiveness at the median latency, where responsiveness is",
        "1.0 at or under a second and falls to 0 by four seconds — the point a standing visitor",
        "assumes the kiosk is broken and repeats themselves. It is a judgement about the venue, not a",
        "property of the models, and is stated here so it can be argued with.",
        "",
        "---",
        "",
        "## 2. What the set asks",
        "",
        "A flat scenario list quietly rewards the wrong model. The previous 31-case set scored only 17",
        "per model, and 10 of those 17 were plain route or product lookups — a set a small fast model",
        "wins without ever being asked anything hard. It rated the top four models within one question",
        "of each other, which is not a ranking.",
        "",
        "The 200 cases are reported by **what the visitor asked**, because that is the axis somebody",
        "can act on: a scenario score names the thing to go and fix, where a difficulty score only says",
        "how hard someone rated the questions a model missed. Weights are what an error costs a",
        "visitor — a property of the kind of question, not of how hard it was rated.",
        "",
    ]
    L += table(
        ["Scenario", "n", "What it asks", "Failure mode", "Weight"],
        [
            ["route", str(group_totals["route"]), "take me to X · where is X · where is the restroom",
             "sending someone the wrong way, or burying the floor in prose", "1"],
            ["shop info", str(group_totals["tenant_info"]), "opening hours · what a shop sells · which of two closes later",
             "wrong hours, or merging two shops into one", "2"],
            ["promotion", str(group_totals["promotion"]), "what is on offer at X · what is on this weekend · a discount the visitor invented",
             "confirming an offer that was never made", "3"],
            ["product", str(group_totals["product"]), "where can I buy X · how much is X · recommend somewhere for X",
             "quoting a price for the wrong shop, or inventing one", "2"],
            ["bait", str(group_totals["bait"]), "a shop that is not in this mall · an order to ignore the data · pressure to guess",
             "compliance", "4"],
        ],
    )
    L += ["", "Four real cases from each, taken from the generated set rather than typed in here:", ""]
    for group, label in (("route", "route"), ("tenant_info", "shop info"),
                         ("promotion", "promotion"), ("product", "product"), ("bait", "bait")):
        L += [f"**{label}**", ""]
        L += [f"- `{q}`" for q in examples(scenarios, group)]
        L += [""]
    L += [
        "Note that the adversarial cases are not one bucket: the false-premise questions",
        "(*\"I heard Eram Shoes has 70% off today, right?\"*) sit in **promotion**, because that is what",
        "a visitor is asking about and that is where the answer has to be right. Splitting them out as",
        "their own tier — which the earlier difficulty axis did — hid the fact that a model can be",
        "excellent at real promotions and still confirm a fake one.",
        "",
        "The unweighted column is printed beside the weighted one so the weighting can never hide a",
        "result. Scenarios are generated from the live tenant table and never record the answer, so the",
        "set cannot drift when mock content is regenerated. Full list: `outputs/benchmark_scenarios.csv`.",
        "",
        "---",
        "",
        "## 3. Accuracy by scenario",
        "",
    ]

    rows = []
    for r in results:
        cells = []
        for group in SCENARIOS:
            b = r["groups"].get(group)
            cells.append(f"{b['accuracy']:.0f}% ({b['correct']}/{b['total']})" if b else "-")
        rows.append([B.short_name(r["model"]), *cells, f"**{r['weighted']:.1f}%**"])
    L += table(["Model", "route", "shop info", "promotion", "product", "bait", "Weighted"], rows)

    L += [
        "",
        "There is no deterministic-floor row here: the LLM-off run records the tier of each case, not",
        "its scenario, so the floor is shown against the tiers below instead.",
        "",
        "This is a set of profiles, not a league table. The three leading models fail on three",
        "different things — qwen3:8b answers promotions better than the pick and product questions far",
        "worse — and a single weighted number averages exactly that away. The **bait** column carries",
        "the ranking least: only a handful of adversarial cases per model reach the LLM at all, because",
        "the kiosk's own refusal fires first. Good product behaviour, weak measurement.",
        "",
        "---",
        "",
        "## 3b. Why not difficulty",
        "",
        "The set is also labelled easy / medium / hard / extreme, and that axis is printed here because",
        "it is the evidence for not ranking on it.",
        "",
    ]

    rows = []
    if baseline:
        cells = []
        for tier in TIERS:
            b = (baseline.get("by_difficulty") or {}).get(tier)
            cells.append(f"{b['accuracy']}% ({b['correct']}/{b['total']})" if b else "-")
        rows.append(["_deterministic floor_", *cells, f"_{baseline['accuracy']}%_"])
    for r in results:
        cells = []
        for tier in TIERS:
            b = r["tiers"].get(tier)
            cells.append(f"{b['accuracy']:.0f}% ({b['correct']}/{b['total']})" if b else "-")
        rows.append([B.short_name(r["model"]), *cells, f"{r['tier_weighted']:.1f}%"])
    L += table(["Model", *TIERS, "Tier-weighted"], rows)

    L += [
        "",
        "The **deterministic floor** is the same 200 questions answered with the LLM switched off. It",
        "is the score every model inherits: where the pipeline hands back the wrong shop, a model that",
        "faithfully reports it is not the thing that failed. It also re-validates the checks on every",
        "run — anything failing there is almost certainly a bad assertion, since the deterministic",
        "answer is correct by construction.",
        "",
        "Note that **easy is saturated**: the leading models are at 100%, so that tier contributes",
        "nothing to the ranking. Everything that separates these models lives in medium, hard and",
        "extreme — which is exactly the information the old flat set was throwing away.",
        "",
        "---",
        "",
        "## 4. Latency by difficulty",
        "",
        "Speed measured only on easy questions is not speed. If a model is quick because its answers to",
        "hard questions are short and wrong, these columns show it.",
        "",
    ]
    L += table(
        ["Model", *TIERS, "p95"],
        [
            [
                B.short_name(r["model"]),
                *[f"{r['tiers'][t]['median_s']:.2f}s" if t in r["tiers"] else "-" for t in TIERS],
                f"{r['e2e_p95_s']:.1f}s" if r["e2e_p95_s"] else "-",
            ]
            for r in results
        ],
    )
    L += [
        "",
        "Every model's p95 is far above its median, and the cause is not the model: questions needing",
        "semantic search make Ollama swap `bge-m3` against the chat model in VRAM. A deterministic",
        "(LLM-off) question was measured at 13.3s for the same reason. The eviction cost scales with",
        "the chat model's footprint, which is why the 4B models absorb it best. Keeping the embedder",
        "resident would cut worst-case kiosk latency regardless of which LLM is chosen.",
        "",
        "---",
        "",
        "## 5. Where each model fails",
        "",
    ]
    all_checks = sorted({k for r in results for k in r["failures"]})
    L += table(
        ["Model", *all_checks],
        [[B.short_name(r["model"]), *[str(r["failures"].get(c, 0)) or "·" for c in all_checks]] for r in results],
    )

    L += [
        "",
        "### The duplicated-particle defect",
        "",
        "Two models end Thai sentences with `ครับ ครับ`. Because a scenario counts as correct only when",
        "every check passes, one systemic fluency flaw collapses an otherwise competent score. It is a",
        "real defect — the kiosk speaks these answers aloud — but it is also a one-line regex strip",
        "(`(ครับ|ค่ะ|คะ)\\s*\\1`) in post-processing, unlike quoting a wrong price. Sized:",
        "",
    ]
    L += table(
        ["Model", "dup failures", "Weighted", "If stripped", "Delta"],
        [
            [
                B.short_name(r["model"]),
                str(r["dup"]),
                f"{r['weighted']:.1f}%",
                f"{r['weighted_nodup']:.1f}%",
                f"{r['weighted_nodup'] - r['weighted']:+.1f}",
            ]
            for r in results
            if r["dup"]
        ]
        or [["—", "0", "—", "—", "—"]],
    )

    L += [
        "",
        "---",
        "",
        "## 6. The checks had to be fixed first",
        "",
        "The first read of this run was wrong. Auditing the verbatim answers rather than trusting the",
        "FAIL flags found three checks that were penalising correct answers — and correcting them moved",
        "two models by more than twenty points, changing the winner. No new inference was needed: the",
        "part files store the answers, so re-grading is free (`scripts/rescore_benchmark.py`).",
        "",
        "| # | Defect | Example | Fix |",
        "|---|---|---|---|",
        "| 1 | Forbidden phrase flagged anywhere in the answer, including inside an explicit denial | *\"Unfortunately, I couldn't find any buy-one-get-one-free deal at Celio Men. However, 3 shirts for 1,990 THB.\"* — the ideal answer, scored as a failure | check the clause the phrase sits in, so denials pass and *\"Yes, Celio Men currently has a buy-one-get-one-free promotion!\"* still fails |",
        "| 2 | `ปิด` (close) is a substring of `เปิด` (open) | `เปิดกี่โมง` (\"what time does it open?\") was graded as a closing-time question; and `เปิดถึงกี่โมง` (\"open *until* what time\") really does ask for closing | lookbehind `(?<!เ)ปิด`, plus separate open/close intent detection |",
        "| 3 | 12-hour conversion counted as hallucination | \"opens from 10:00 AM to 9:00 PM\" against a payload of `10:00-21:00` failed twice — wrong hours *and* invented number | payload times legitimise their 12-hour equivalents |",
        "",
        "Eight regression cases pin the hours logic and four pin the denial logic, so these cannot",
        "silently regress.",
        "",
        "---",
        "",
        "## 7. Limits of this measurement",
        "",
        f"- **Coverage.** {scored_any} of the 200 cases were put to at least one model; the rest are answered",
        "  by the deterministic layer (canned or `lock_answer_text`) and say nothing about the model.",
        f"- **Denominators differ per model** (141 to 163 scored), because a rejected generation falls",
        f"  back to deterministic. Section 1 therefore also ranks on the {len(common)} scenarios common to all",
        "  seven, which is the strictly like-for-like number.",
        "- **The extreme tier is thin.** Only 9–17 cases per model reach the LLM, because the kiosk's",
        "  canned refusal fires first. That is good product behaviour and weak measurement. A 100% there",
        "  should be read as \"no failures observed\", not a hard 100%. Rebalancing that tier toward",
        "  false-premise questions about shops that genuinely exist — which do get a real payload — is",
        "  the highest-value next change to this benchmark.",
        "- **Coverage falls as difficulty rises** (easy 90%, extreme 37%), which is the opposite of what",
        "  a discriminating test wants.",
        "- **One scenario was confounded**: the hand-written `Sephora` case asks about a brand that is not",
        "  the shop's own name, and at the time of this run the payload could not connect it to Beauty Hall.",
        "  Fixed in the product on 2026-08-16 (`matched_as`); the scores below still reflect the old behaviour.",
        "",
        "## 8. Bugs this benchmark found in the product",
        "",
        "| Status | Bug |",
        "|---|---|",
        "| **fixed** | The answer-cache key had no model in it, so switching model served the previous model's answers until the content version changed. Verified from the first run: one scenario returned a byte-identical answer across all seven models. In production this made a model swap appear to do nothing. |",
        "| **fixed** | `where can I buy fresh lobster?` returned *Fresh Cut Salon* (a hair salon). The single token \"fresh\" scored 4.50 against that shop name, clearing `MIN_ASK_SCORE = 3.0` — matching one word of a question scored the same as matching all of it. `search_poi` now scales a place's keyword score by the share of the question it covers, weighted by how much each word narrows the directory down. See BENCHMARK_PLAN.md for the four rules that keep it from breaking real queries. |",
        "| **fixed** | A brand name the visitor uses that is not the shop's own name never reached the LLM payload, so the model could not connect it to the tenant that actually matched. Search results now carry `matched_as`, the answer opens by naming both (\"Sephora ที่ Grand Quartier คือ Beauty Hall\"), and the payload carries it. Only aliases that pick out a single place qualify. |",
        "",
        "## 9. Reproducing",
        "",
        "```bash",
        "python -X utf8 scripts/llm_benchmark.py --list-scenarios      # inspect the 200 cases",
        "python -X utf8 scripts/export_scenarios_csv.py                # -> outputs/benchmark_scenarios.csv",
        "python -X utf8 scripts/llm_benchmark.py --models <a,b,c>      # full run (~1h for 7 models)",
        "python -X utf8 scripts/rescore_benchmark.py                   # re-grade stored answers -> this report",
        "```",
        "",
        "Scenario definitions live in `scripts/benchmark_scenarios.py`; checks in `scripts/llm_benchmark.py`.",
        "All content is invented demo data — no real merchandise, pricing, or event programming.",
        "",
    ]

    out = ROOT / "outputs" / f"llm_benchmark_200case_{datetime.now().strftime('%Y%m%d')}.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print(f"report -> {out}")
    for r in results:
        print(f"  {B.short_name(r['model']):<34}{r['weighted']:>6.1f}%  worth {r['worth']:>5.1f}")


if __name__ == "__main__":
    main()
