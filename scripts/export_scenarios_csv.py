#!/usr/bin/env python3
"""Export the benchmark scenario set to CSV.

One row per test case, with the tier it belongs to and what a correct answer has to do. Two
extra columns are filled in when the matching run artefacts exist:

    baseline_pass  did the deterministic layer (LLM off) answer it correctly?
    llm_scored     did the LLM actually run, or did a canned/locked answer handle it?

`llm_scored` matters when reading any accuracy number: a scenario the deterministic layer
answers on its own tells you nothing about the model, and the extreme tier loses most of its
cases that way — the kiosk's canned refusal fires before the LLM is ever called.

Usage:
    python -X utf8 scripts/export_scenarios_csv.py
    MUKUJO_KIOSK_DB_PATH=/tmp/copy.db python -X utf8 scripts/export_scenarios_csv.py   # while a run holds the live DB
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

import Routing_Map_Prototype.scripts.llm_benchmark as B  # noqa: E402
from Routing_Map_Prototype.scripts.benchmark_scenarios import (  # noqa: E402
    SCENARIO_WEIGHTS,
    scenario_of,
)
from Routing_Map_Prototype.scripts.benchmark_scenarios import TARGETS  # noqa: E402

COLUMNS = [
    "id",
    "difficulty",
    "scenario",
    "weight",
    "language",
    "intent_group",
    "question",
    "asked_after",
    "must_state",
    "must_admit_unknown",
    "must_not_say",
    "bait_brand",
    "tags",
    "baseline_pass",
    "llm_scored",
]


def load_baseline_failures() -> set[str] | None:
    path = ROOT / "outputs" / "llm_benchmark_baseline.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return {f["question"] for f in data.get("failures", [])}


def load_llm_scored() -> dict[str, bool]:
    """Whether the LLM ran, taken from any completed per-model part file.

    Read from every part rather than one: a scenario counts as model-scored if the LLM ran
    for it anywhere, so a single model's early crash doesn't mislabel the whole set.
    """
    scored: dict[str, bool] = {}
    parts = ROOT / "outputs" / "llm_bench_parts"
    for part in sorted(parts.glob("*.json")):
        try:
            rows = json.loads(part.read_text(encoding="utf-8")).get("rows", [])
        except json.JSONDecodeError:
            continue  # a part still being written
        for row in rows:
            scored[row["question"]] = scored.get(row["question"], False) or bool(row["llm_used"])
    return scored


def main() -> None:
    B.DIRECTORY_NAMES = B.all_directory_names()
    scenarios = B.build_scenario_set()
    baseline_failures = load_baseline_failures()
    llm_scored = load_llm_scored()

    out = ROOT / "outputs" / "benchmark_scenarios.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig: Excel opens a plain utf-8 CSV as mojibake, and every question here is Thai.
    with out.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for index, s in enumerate(scenarios, start=1):
            writer.writerow(
                {
                    "id": index,
                    "difficulty": s.difficulty,
                    "weight": SCENARIO_WEIGHTS.get(scenario_of(s.intent_group), 1.0),
                    "scenario": scenario_of(s.intent_group),
                    "language": s.language,
                    "intent_group": s.intent_group,
                    "question": s.question,
                    "asked_after": s.preamble[0] if s.preamble else "",
                    "must_state": s.must_state or "",
                    "must_admit_unknown": "yes" if s.expect_negation else "",
                    "must_not_say": " | ".join(s.forbid),
                    "bait_brand": s.bait_brand or "",
                    "tags": " ".join(sorted(s.tags)),
                    "baseline_pass": (
                        ""
                        if baseline_failures is None
                        else ("no" if s.question in baseline_failures else "yes")
                    ),
                    "llm_scored": (
                        "" if not llm_scored else ("yes" if llm_scored.get(s.question) else "no")
                    ),
                }
            )

    counts: dict[str, int] = {}
    for s in scenarios:
        counts[s.difficulty] = counts.get(s.difficulty, 0) + 1
    print(f"{len(scenarios)} scenarios -> {out}")
    for tier, target in TARGETS.items():
        got = counts.get(tier, 0)
        flag = "" if got == target else f"  (target {target})"
        print(f"  {tier:<8} {got}{flag}")
    if llm_scored:
        ran = sum(1 for s in scenarios if llm_scored.get(s.question))
        print(f"  LLM actually ran on {ran}/{len(scenarios)}")


if __name__ == "__main__":
    main()
