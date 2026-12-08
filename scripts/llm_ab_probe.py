#!/usr/bin/env python3
"""A/B probe for candidate LLM phrasing models (see ASSISTANT_UPGRADE_PLAN.md Phase B).

Runs the LLM-grounded scenario paths through answer_kiosk_question with a given Ollama
model and records warm latency + answers, so models can be compared side by side.

Usage (run with -X utf8 on Windows):
    python -X utf8 scripts/llm_ab_probe.py qwen3:4b-instruct
Results land in outputs/llm_ab_<model>.json.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api  # noqa: E402

# (question, language) — only paths where the LLM actually phrases the answer.
# Locked answers (recommendation, promo overview) and canned intents skip the LLM by design.
SCENARIOS = [
    ("Beauty Hall เปิดกี่โมง", "th"),
    ("Sephora มีโปรโมชั่นอะไรไหม", "th"),
    ("พาไป Sephora", "th"),
    ("ห้องน้ำอยู่ไหน", "th"),
    ("what time does Beauty Hall open?", "en"),
    ("take me to Sephora", "en"),
    ("tell me about Cultura Books", "en"),
]


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: llm_ab_probe.py <ollama-model-name>")
    model = sys.argv[1]

    api.tools.llm.enabled = True
    api.tools.llm.model = model
    api.tools.llm.timeout = 120.0

    # Warmup: load the model into VRAM so measurements below are warm-path.
    warm_start = time.perf_counter()
    api.tools.answer_kiosk_question(SCENARIOS[0][0], language=SCENARIOS[0][1])
    warm_s = time.perf_counter() - warm_start

    results = []
    for text, language in SCENARIOS:
        start = time.perf_counter()
        response = api.tools.answer_kiosk_question(text, language=language, session_id=f"ab-{model}")
        elapsed = time.perf_counter() - start
        results.append(
            {
                "question": text,
                "language": language,
                "seconds": round(elapsed, 2),
                "llm_used": response.get("llm_used"),
                "intent": response.get("intent"),
                "answer": response.get("answer_text"),
            }
        )
        print(f"[{elapsed:5.2f}s] {'LLM' if response.get('llm_used') else 'det'} {text}")
        print(f"        -> {response.get('answer_text')}")

    llm_times = [r["seconds"] for r in results if r["llm_used"]]
    summary = {
        "model": model,
        "first_call_seconds": round(warm_s, 2),
        "llm_calls": len(llm_times),
        "warm_mean_seconds": round(sum(llm_times) / len(llm_times), 2) if llm_times else None,
        "warm_max_seconds": max(llm_times) if llm_times else None,
        "results": results,
    }

    out_dir = ROOT / "outputs"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"llm_ab_{re.sub(r'[^a-zA-Z0-9._-]+', '_', model)}.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nmodel={model} first_call={warm_s:.1f}s warm_mean={summary['warm_mean_seconds']}s")
    print(f"saved -> {out_path}")


if __name__ == "__main__":
    main()
