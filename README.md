# Mukujo — Indoor Navigator

An AI voice assistant for mall kiosks: ask it for directions, shop info, promotions, or
products in Thai or English, and it answers by speech — grounded in verified facts, never
a guess.

Built as a Super AI Engineer Season 6 (TCC Technology) final project. The prototype runs on
**Grand Quartier**, a mock mall built for this project, standing in for the original target
venue (One Bangkok) due to data-access and copyright constraints — the architecture,
benchmarks, and pipeline are unchanged by that substitution.

## Why it's different

Most "AI kiosk" demos let a language model answer directly, which means it can invent a
route, a price, or a shop that doesn't exist. Mukujo doesn't let the model touch facts at
all:

1. **Evidence Layer decides first.** Routing (Dijkstra over a hand-verified graph), shop/
   product search (ranked, not keyword-matched), and direct database lookups (hours,
   promotions) all run *before* any language model sees the question.
2. **The LLM only rephrases.** `qwen3:4b-instruct` turns the Evidence Layer's facts into
   natural speech — it is never allowed to add a fact that wasn't already there.
3. **Below a confidence threshold, it refuses.** A polite "I don't know" beats a confident
   wrong answer at a mall information desk.

```
Voice Input → Understand (STT + language ID) → Intent Router
→ Confident enough? → [No: refuse | Yes: Evidence Layer → LLM phrasing] → Answer → Speech
```

## What it looks like

| Home | Route drawn | Units list | Phone hand-off |
|---|---|---|---|
| ![Kiosk home](outputs/prototype_images/10_kiosk_home.png) | ![Route drawn](outputs/prototype_images/12_kiosk_route_drawn.png) | ![Units list](outputs/prototype_images/16_kiosk_units.png) | ![Phone hand-off](outputs/prototype_images/17_phone_handoff.png) |

More screenshots (search, refusal, pricing, route-graph build): [`outputs/prototype_images/`](outputs/prototype_images/).

## What was actually measured

Every number below came from running the kiosk's real pipeline against real speech/text,
not synthetic benchmarks. Full methodology and raw results: [`docs/`](docs/).

| Layer | Winner | Why | Source |
|---|---|---|---|
| **STT** | `faster-whisper large-v3-turbo` | Only local model that clears both axes: Thai WER 0.07 *and* 75% English brand-name retention, 100% language-ID. A model with better raw Thai accuracy (Typhoon-whisper) was disqualified for mangling English brand names. | [`docs/AI_BENCHMARK_REPORT.md`](docs/AI_BENCHMARK_REPORT.md) |
| **LLM** | `qwen3:4b-instruct` | 94.0% weighted accuracy across 200 stratified test cases, 1.19s median latency, 3.4 GB VRAM — the smallest model tested is also the most accurate. Every model with similar accuracy needs 50–80% more VRAM and runs slower. | [`outputs/llm_benchmark_200case_20260822.md`](outputs/llm_benchmark_200case_20260822.md) |
| **TTS** | `F5-TTS-THAI` (Thai) + `Kokoro-82M` (English) | 0/10 "replied instead of read" on round-trip intelligibility tests, vs. 3/10 for a cloud alternative that occasionally invented directions never produced by the router. | [`outputs/tts_benchmark_20260811.md`](outputs/tts_benchmark_20260811.md) |

## Running it

See [`HOW_TO_RUN.md`](HOW_TO_RUN.md) for the one-command local setup
(`start_kiosk.ps1` / `start_kiosk.bat`), or [`docs/PLUGGABLE_ARCHITECTURE.md`](docs/PLUGGABLE_ARCHITECTURE.md)
for the Docker / GPU-free / cloud-provider deployment path (SQLite ↔ PostgreSQL+pgvector,
local ↔ OpenRouter LLM, all swappable by environment variable).

## Documentation map

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — data flow, tech stack, how data gets from floor plan to voice answer
- [`docs/PLUGGABLE_ARCHITECTURE.md`](docs/PLUGGABLE_ARCHITECTURE.md) — swappable DB/LLM/STT providers, Docker deployment
- [`docs/SOFTWARE_ARCHITECTURE.md`](docs/SOFTWARE_ARCHITECTURE.md) / [`docs/SLIDE_ARCHITECTURE.md`](docs/SLIDE_ARCHITECTURE.md) / [`docs/DIAGRAMS.md`](docs/DIAGRAMS.md) — Mermaid diagrams at three levels of detail
- [`docs/CONTENT_MODEL.md`](docs/CONTENT_MODEL.md) — tenant/product/promotion data model (all invented demo data)
- [`docs/BENCHMARK_PLAN.md`](docs/BENCHMARK_PLAN.md) — benchmark methodology
- [`docs/AI_BENCHMARK_REPORT.md`](docs/AI_BENCHMARK_REPORT.md) / [`docs/OPENROUTER_LLM_BENCHMARK.md`](docs/OPENROUTER_LLM_BENCHMARK.md) — full STT/LLM/TTS results
- [`docs/FEATURE_ROADMAP.md`](docs/FEATURE_ROADMAP.md) — what's shipped, what's next
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) — the 5-minute pitch demo, timed and verbatim
- [`docs/archive/`](docs/archive/) — superseded planning docs, kept for history, not current

## Status

All content (tenants, products, prices, promotions) is invented demo data — no real
merchandise, pricing, or event programming from any venue. The mall geometry and route
graph are unchanged from the original prototype design.
