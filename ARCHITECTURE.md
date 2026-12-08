# Mukujo — Data Workflow & Tech Stack Architecture

Date: 2026-07-07
Scope: how data flows through the system (offline preparation → runtime pipeline → user),
which technology handles each stage, and what changes on the path to production.

> **Partly superseded (2026-08-11).** The storage and model-hosting layers described below —
> "three local processes", SQLite, the `.npy` vector index — are now pluggable: PostgreSQL +
> pgvector, switchable LLM/STT providers, and a Docker stack. See
> [PLUGGABLE_ARCHITECTURE.md](PLUGGABLE_ARCHITECTURE.md). The offline data preparation and the
> routing-graph design in this document are unchanged.

---

## 1. System at a glance

```
                        OFFLINE (data preparation, run once per venue update)
┌─────────────────────────────────────────────────────────────────────────────┐
│  QGIS (manual walkway drawing)         Venue floor plan / CAD / survey      │
│        │ shapefile                            │ digitize                    │
│        ▼                                      ▼                             │
│  manual_routes/walkways3.shp     data_processed/*.geojson                   │
│        │                          (units, corridors, pois, levels,          │
│        │ build_routes_from_        walkways, vertical_connectors)           │
│        │ manual_walkways.py                   │                             │
│        ▼                                      │                             │
│  data_routing/routing_nodes.geojson           │                             │
│  data_routing/routing_edges.geojson           │                             │
│        │                                      │                             │
│        │          generate_mock_directory.py  │                             │
│        │                    │                 │                             │
│        │                    ▼                 │                             │
│        │   data_processed/mock_venue_directory.json                         │
│        │   (100 tenants: names TH/EN, category, hours, promotions,          │
│        │    keywords — validated by validate_mock_directory.py)             │
└────────┼────────────────────┼─────────────────┼─────────────────────────────┘
         ▼                    ▼                 ▼
                        RUNTIME (three local processes)
┌─────────────────────────────────────────────────────────────────────────────┐
│ Ollama :11434          Kiosk API :8765 (FastAPI)      F5-TTS backend :8000  │
│ qwen3:4b-instruct  ◄── the brain: search, intents, ──►  F5-TTS-THAI         │
│ (phrasing only)        Dijkstra routing, sessions,      (Thai voice,        │
│                        STT (in-process), TTS proxy,     own venv)           │
│                        Kokoro EN TTS (in-process),                          │
│                        QR, static webapp                                    │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                ▼
              Browser kiosk UI (Vue 3 + Three.js, no build step)
              + phone view via QR (mobile-route.html, same map module)
```

---

## 2. Offline data pipeline

The principle: **everything the assistant can say or route is prepared and validated
offline; the runtime never invents data.**

| Stage | Input | Tool | Output |
| --- | --- | --- | --- |
| 1. Digitize venue | Floor plan / survey imagery | QGIS (manual) | `data_processed/units.geojson`, `corridors`, `pois`, `levels`, `walkways`, `vertical_connectors` |
| 2. Draw walkways | Corridor centerlines | QGIS (manual line layer) | `manual_routes/walkways3.shp` |
| 3. Build route graph | walkways shapefile + unit polygons | `scripts/build_routes_from_manual_walkways.py` (Python, shapely/pyshp) | `data_routing/routing_nodes.geojson` (832 nodes), `routing_edges.geojson` (867 edges) — every routable unit gets a snap point onto the graph |
| 4. Generate directory | unit IDs + category templates | `scripts/generate_mock_directory.py` | `data_processed/mock_venue_directory.json` (100 tenants, TH/EN names, hours, promotions, search keywords) |
| 5. Validate | steps 3+4 outputs | `scripts/validate_mock_directory.py` + pytest suite | fails fast on unit-ID mismatches, unroutable tenants, missing fields |

**Why a manually drawn graph instead of auto-generated navmesh:** the route graph is the
product's trust anchor. A human-verified centerline network is small (hundreds of edges),
auditable, and never routes through walls. This is the "verified indoor routing" differentiator.

### Language & behavior config (also data, not code)

`config/kiosk_language.json` holds everything language- or venue-specific:
intent word lists, Thai/English stopwords, synonyms (หิว→food, แซลมอน→sushi…), name/category
aliases, venue facts (hours/parking/wifi), canned answers (TH+EN), category labels/icons,
mock activities, English-cue words for language detection. **Changing assistant behavior for
a new venue is mostly editing this file, not code.**

---

## 3. Runtime pipeline (one visitor question, end to end)

```
 ①INPUT          ②UNDERSTAND                ③DECIDE (deterministic)         ④PHRASE        ⑤SPEAK/SHOW
┌─────────┐   ┌──────────────────┐   ┌───────────────────────────────┐   ┌───────────┐   ┌─────────────┐
│ mic     │   │ faster-whisper   │   │ classify_intent (word lists)  │   │ qwen3:4b  │   │ TTS router  │
│ (webm)  ├──►│ large-v3-turbo   ├──►│  ├ route/tenant → Dijkstra    ├──►│ -instruct │──►│ th→F5-TTS   │
│         │   │ CUDA, in-process │   │  ├ recommendation → fuzzy     │   │ via Ollama│   │ en→Kokoro   │
│ typed   │   │ auto language    │   │  │   search (Levenshtein +    │   │ grounded  │   │ + disk cache│
│ text    ├──►│ detect_language()│   │  │   pythainlp segmentation)  │   │ JSON only │   │ + sentence  │
└─────────┘   │ Thai script wins │   │  ├ promotion/activity/venue/  │   │ locked    │   │   queue     │
              └──────────────────┘   │  │   feedback → config data   │   │ answers   │   └─────────────┘
                                     │  └ low-confidence → polite no │   │ skip LLM  │   ┌─────────────┐
                                     │ SessionStore (follow-ups,     │   └───────────┘   │ action field│
                                     │  ordinals, 30-min TTL)        │                   │ show_route /│
                                     └───────────────────────────────┘                   │ show_units  │
                                                                                         │ → UI screen │
                                                                                         └─────────────┘
```

Stage details:

1. **Input** — `POST /api/stt` (voice) or `/api/ask` (text). STT runs in-process
   (faster-whisper, `int8_float16` on CUDA, `language=auto`).
2. **Understand** — `detect_language()`: Thai script → th; English cue words → en; bare
   names keep the UI language. Thai text goes through pythainlp word segmentation **before**
   normalization (normalization strips vowel marks and would break dictionary lookup).
3. **Decide (deterministic core)** — `classify_intent()` over config word lists, priority:
   venue_info → activity → promotion → route/tenant_info/recommendation/facility →
   conversational → search fallback. Tools produce the *facts*: Dijkstra shortest path over
   the routing graph, fuzzy search (Levenshtein + token scoring, `MIN_ASK_SCORE=3.0`
   confidence gate), directory lookups, session memory for follow-ups ("ร้านที่สอง").
   Every response carries `action`: `show_route` | `show_units` | null.
4. **Phrase** — Ollama `qwen3:4b-instruct` receives the tool result as JSON and **only
   rephrases it** (grounded prompting, `/no_think`, `sanitize_answer` guard). Canned and
   locked answers (recommendations, promo overview, activities) skip the LLM entirely
   (13–23 ms). If Ollama is down, deterministic answers still serve — graceful degradation.
5. **Speak/Show** — TTS routed by answer language: Thai → F5-TTS-THAI microservice
   (separate venv/process, port 8000; disk cache keyed by voice+speed+text); English →
   Kokoro-82M ONNX on CPU (zero VRAM). Frontend splits answers at sentence boundaries and
   plays a prefetched audio queue. The `action` field drives navigation: route page with the
   3D route drawn, or the unit directory with suggested shops.

### Latency budget (measured, warm)

| Path | Time |
| --- | --- |
| Canned/locked answer (text) | 13–23 ms |
| LLM-grounded answer | 0.7–1.2 s |
| STT (short utterance) | ~0.9 s |
| TTS cache hit | 0.01–0.03 s |
| Canned voice-to-voice | ~0.95 s |

The enabling constraint: the whole stack fits the RTX 4060's 8 GB VRAM
(qwen3:4b ~2.5 GB + whisper turbo ~1.5 GB + F5-TTS ~2 GB ≈ 6.25 GB, Kokoro on CPU).

---

## 4. Tech stack summary

| Layer | Technology | Why this choice |
| --- | --- | --- |
| Map digitizing | QGIS + shapefiles/GeoJSON | Free, standard GIS formats, human-auditable |
| Route graph build | Python (shapely, pyshp) | One-shot script, versioned outputs |
| Backend API | FastAPI + Uvicorn (Python 3.12) | Async, pydantic validation, one process serves API + static webapp |
| Routing | Dijkstra over GeoJSON node/edge graph (pure Python) | Graph is small; no DB needed; deterministic |
| Search | Levenshtein + token scoring + pythainlp segmentation | Handles Thai (no spaces) and misspellings ("sefora") without external services |
| Thai NLP | pythainlp | De-facto standard Thai word segmentation |
| LLM | Ollama + qwen3:4b-instruct (swap via `MUKUJO_KIOSK_OLLAMA_MODEL`) | Local, fits VRAM, strong TH/EN; grounded-phrasing-only makes 4B safe |
| STT | faster-whisper large-v3-turbo (CTranslate2, CUDA int8) | One model for TH+EN **and** it detects the spoken language |
| TTS (Thai) | F5-TTS-THAI (VIZINTZOR), separate venv/microservice | Won the quality bake-off in `TEST TTS/`; isolated because its torch deps conflict |
| TTS (English) | Kokoro-82M (kokoro-onnx, CPU) | Near-instant, top English quality, zero VRAM |
| Frontend | Vue 3 + Three.js via CDN (no build step) | Kiosk = one page; zero toolchain keeps iteration fast |
| Mobile hand-off | QR (qrcode lib) → `mobile-route.html`, shared `map-renderer.js` ES module | One tested 3D render path for kiosk and phone; LAN-only by design |
| Config/data | JSON files in git (`config/`, `data_*`) | Reviewable diffs; venue behavior changes without code changes |
| Testing | pytest (108 tests, LLM mocked) + Playwright scripts + `latency_benchmark.py` | Deterministic core is fully testable offline |

---

## 5. Design rules that shaped this architecture

1. **Routes come only from the graph.** The LLM never describes a path the router didn't
   compute. This is non-negotiable (see README "Do Not Do").
2. **Deterministic first, LLM last.** Facts are resolved by tools; the LLM is a phrasing
   layer with locked-answer escape hatches where its paraphrasing proved worse. Consequence:
   nearly all bugs live in the deterministic layer and are found with the LLM **off**
   (scenario-probe method, `AGENT_OPTIMIZATION_PLAN.md`).
3. **Config over code.** Words, synonyms, venue facts, canned answers, categories live in
   `kiosk_language.json` — swap venues by swapping data.
4. **Isolate conflicting ML runtimes.** F5-TTS's dependency stack runs as its own
   microservice; everything else stays in one process. Add new engines behind `/api/tts`,
   never inside the frontend.
5. **Fit the VRAM budget.** Every model choice starts from "does the whole stack stay under
   8 GB"; overflow costs more latency than any single model upgrade wins.
6. **Explicit contracts to the UI.** The `action` field tells the frontend which screen to
   show; the frontend never infers behavior from payload shape.

---

## 6. Path to production (what changes per stage)

| Stage | Replace | With | Notes |
| --- | --- | --- | --- |
| Real venue data | `generate_mock_directory.py` output | ETL from the mall's tenant CMS / leasing system (nightly job → same `mock_venue_directory.json` schema) | Keep the schema; only the producer changes. Add a validation gate (`validate_mock_directory.py` pattern) in the ETL |
| Real map | hand-digitized single floor | full multi-floor digitization + `vertical_connectors` (escalators/lifts) wired into the graph | Graph format already supports it; router needs floor-transition edge weights |
| Promotions/activities | static config blocks | CMS feed with validity windows | Same canned/locked answer path |
| Kiosk hardware | browser window | Chromium kiosk mode on the unit, portrait 1080×1920, touch + mic array | UI already full-viewport portrait; add watchdog/auto-restart |
| Deployment | 3 hand-started processes | one supervisor (NSSM services or docker-compose with GPU passthrough) + health-check restarts | `/api/health` already reports every subsystem |
| Multiple kiosks | single `default_start_id` | per-kiosk config (start node, name) served at boot | Session store may move to Redis if kiosks share a backend |
| Analytics | none | log intents/latencies (already structured) → dashboard | Never log raw audio; transcripts only, retention policy |
| Languages | TH/EN | add language N = new config blocks + STT already multilingual + TTS engine per language behind the same router | Architecture is language-count agnostic |

---

## 7. Key file map

| Path | Role |
| --- | --- |
| `scripts/grand_quartier_kiosk_api.py` | The brain: API, intents, tools, routing, search |
| `scripts/kiosk_llm.py` | Ollama client, grounding prompts, session store, sanitizers |
| `scripts/kiosk_voice.py` | WhisperSTT (in-process), F5TTSClient (proxy), Kokoro EN, TTS cache |
| `scripts/kiosk_qr.py` | LAN IP detection, QR generation, mobile URLs |
| `config/kiosk_language.json` | All language/venue behavior data |
| `data_processed/` | Venue geometry + tenant directory |
| `data_routing/` | The verified route graph |
| `webapp/kiosk.html` + `kiosk-vue.js` + `kiosk.css` | Kiosk UI (Vue, no build) |
| `webapp/map-renderer.js` | Shared Three.js 3D map module (kiosk + mobile) |
| `webapp/mobile-route.html` | Phone view opened by QR |
| `tests/` | 108 deterministic tests |
| `HOW_TO_RUN.md` | Ops: start order, health checks, troubleshooting |
