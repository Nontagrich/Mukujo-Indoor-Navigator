# Mukujo — Software Architecture (Mermaid)

How the code is *built*: processes, layers, modules, and the dependencies between them.
Companion to two existing documents, not a replacement for either — [ARCHITECTURE.md](ARCHITECTURE.md)
describes how data flows through the system in prose, and [DIAGRAMS.md](DIAGRAMS.md) diagrams the
*processes* (RAG scoring, intent classification, benchmark method). This file diagrams the
*structure*.

Every module name, dependency edge, class, and line count below was read out of the source
tree rather than recalled, so the graphs match what is actually there. When they stop
matching, the code is right and this file is wrong.

Diagrams render on GitHub, VS Code (Markdown Preview Mermaid Support), Obsidian, Notion, and
[mermaid.live](https://mermaid.live). Export to PNG/SVG with `scripts/export_diagram_images.py`.

---

## Contents

| # | Diagram | Answers |
| --- | --- | --- |
| [1](#1-container-view) | Container view | What processes exist and what talks to what |
| [2](#2-layered-architecture) | Layered architecture | Which layer is allowed to decide what |
| [3](#3-module-dependency-graph) | Module dependency graph | What imports what, and where that leaks |
| [4](#4-runtime-component-view) | Runtime component view | What the API object graph looks like in memory |
| [5](#5-a-request-through-the-layers) | A request through the layers | Where a call spends its time and its trust |
| [6](#6-extension-points) | Extension points | Where to plug in a new model or database |
| [7](#7-data-stores-and-artefacts) | Data stores and artefacts | What is authored, what is generated, what is disposable |
| [8](#8-frontend-structure) | Frontend structure | How the browser side is put together |
| [9](#9-deployment-topologies) | Deployment topologies | The three supported ways to run it |

---

## 1. Container view

Five processes at most, and only one of them is required. Everything optional degrades to a
working kiosk with less capability rather than an error — the deterministic core answers and
routes with no models running at all.

```mermaid
flowchart TB
    subgraph CLIENT["Clients"]
        direction LR
        KIOSK["Kiosk browser<br/>Vue 3 + Three.js<br/><i>no build step</i>"]
        PHONE["Visitor phone<br/><i>same LAN only</i>"]
        ADMIN["Analytics page"]
    end

    API["<b>Kiosk API</b> · :8765<br/>FastAPI + Uvicorn<br/><i>scripts/grand_quartier_kiosk_api.py</i><br/>14 endpoints · serves the webapp too"]

    subgraph MODELS["Model hosts — each optional"]
        direction LR
        OLLAMA["Ollama · :11434<br/>qwen3:4b-instruct · bge-m3"]
        F5["F5-TTS-THAI · :8000<br/>own venv, own process"]
        OR["OpenRouter<br/><i>cloud, GPU-less path</i>"]
    end

    subgraph INPROC["In-process, inside the API"]
        direction LR
        WHISPER["faster-whisper<br/>large-v3-turbo · CUDA"]
        KOKORO["Kokoro-82M<br/>ONNX on CPU"]
    end

    STORE[("Content store<br/>SQLite <i>or</i> PostgreSQL + pgvector")]
    FILES[("Map + index files<br/>GeoJSON · .npy · JSON config")]

    KIOSK -->|"HTTP + JSON"| API
    PHONE -->|"HTTP"| API
    ADMIN -->|"HTTP"| API
    API --> STORE
    API --> FILES
    API -->|"chat · embed"| OLLAMA
    API -->|"synthesize TH"| F5
    API -.->|"chat · transcribe<br/>when no GPU"| OR
    API --- INPROC
    KIOSK -.->|"QR hand-off"| PHONE
```

**Why F5-TTS is a separate process and Whisper is not.** faster-whisper's dependencies coexist
with the API's; F5-TTS-THAI needs its own torch build and would otherwise dictate the whole
project's dependency set. The cost is real and paid knowingly: F5 is the one component with no
watchdog, and a restart of it invalidates the voice id the API cached — see the recovery path
in `F5TTSClient.synthesize`.

---

## 2. Layered architecture

The rule the whole design rests on: **the layer that decides is deterministic code, and the
model layer only phrases what that code already decided.** That is what makes accuracy
checkable by a test rather than by reading answers.

```mermaid
flowchart TB
    L1["<b>Transport</b><br/>FastAPI routes · Pydantic request models · static file mount<br/><i>knows HTTP, knows nothing about shops</i>"]
    L2["<b>Orchestration</b><br/><i>answer_kiosk_question</i> → <i>_answer_by_intent</i><br/>language detection · intent routing · session context"]
    L3["<b>Decision — deterministic</b><br/>search_poi scoring · Dijkstra · confidence gate · directory lookups<br/><b>produces the facts</b>"]
    L4["<b>Phrasing — model</b><br/>qwen3:4b-instruct receives the facts as JSON and rewords them<br/><b>may not add, remove or change a fact</b>"]
    L5["<b>Storage + assets</b><br/>ContentDB · GeoJSON graph · embedding index · language config"]
    L6["<b>Model clients</b><br/>LLM · STT · TTS — one interface each, provider behind it"]

    L1 --> L2 --> L3 --> L4
    L3 --> L5
    L2 --> L5
    L4 --> L6
    L2 --> L6
    L3 -.->|"locked answers skip phrasing entirely<br/>13–23 ms"| L1
    L4 --> L1

    NOTE["Testability follows from the direction of this arrow:<br/>because L3 decides and L4 only speaks, every claim the kiosk makes<br/>can be asserted against L3's output with the model switched off."]
    L3 -.- NOTE
```

**The deterministic floor.** The whole scenario suite runs with the LLM disabled and scores
99%. Any check that fails in that mode is a broken check, not a broken model — this is
established before any model is scored, so the benchmark measures phrasing, not retrieval.

---

## 3. Module dependency graph

Real edges, from parsing the imports. Solid arrows are runtime dependencies; dashed arrows are
the two that cross a layer boundary the wrong way.

```mermaid
flowchart TB
    subgraph APP["Application"]
        API["<b>grand_quartier_kiosk_api</b><br/>2817 lines · FastAPI app + tools<br/><i>fastapi · pydantic · numpy · pythainlp</i>"]
    end

    subgraph SUPPORT["Supporting modules"]
        direction LR
        DB["<b>content_db</b><br/>972 lines<br/><i>psycopg</i>"]
        LLM["<b>kiosk_llm</b><br/>468 lines<br/><i>requests</i>"]
        VOICE["<b>kiosk_voice</b><br/>552 lines<br/><i>faster_whisper · av<br/>soundfile · kokoro_onnx</i>"]
        QR["<b>kiosk_qr</b><br/>58 lines<br/><i>qrcode</i>"]
    end

    subgraph TOOLING["Offline tooling — never imported at runtime"]
        direction LR
        SEED["migrate_from_json<br/>mock_catalog<br/>generate_mock_directory"]
        BUILD["build_routes_from_manual_walkways<br/>build_embeddings"]
        BENCH["benchmark_scenarios · llm_benchmark<br/>stt_benchmark · tts_benchmark"]
        DECKS["make_poster_charts · build_pitch_deck<br/>export_diagram_images"]
    end

    API --> DB
    API --> LLM
    API --> VOICE
    API --> QR
    API --> SEED
    DB -.->|"MAX_HISTORY_TURNS"| LLM
    VOICE -.->|"openrouter_api_key<br/>DEFAULT_OPENROUTER_URL"| LLM
    SEED --> DB
    BENCH -.->|"drives over HTTP,<br/>not by import"| API
    BUILD --> FILES[("data_routing/<br/>data_processed/")]
    DECKS --> OUT[("outputs/")]
```

**The two dashed edges are the honest weak point.** `content_db` imports a conversation
constant from `kiosk_llm`, and `kiosk_voice` reaches into `kiosk_llm` for the OpenRouter
credential helper. Neither is wrong at runtime, but both mean the storage and voice modules
cannot be used without the model-client module present. The shared pieces — `MAX_HISTORY_TURNS`
and the credential loader — belong in a small `kiosk_config` module that all three import.
Worth doing before a fifth module joins and the cycle stops being obvious.

Note also what is *not* an edge: benchmarks drive the API over HTTP. That keeps a benchmark
honest — it measures what a visitor's browser would get, not what an internal function returns.

---

## 4. Runtime component view

One `GrandQuartierKioskTools` instance is built at import time and holds everything. Composition,
not inheritance, everywhere except the two provider pairs.

```mermaid
classDiagram
    class GrandQuartierKioskTools {
        +places : list
        +adjacency : dict
        +search_poi(query) dict
        +get_route(from, to) dict
        +answer_kiosk_question(text) dict
        -_shortest_path(a, b) dict
        -_semantic_scores(query) dict
    }
    class ContentDB {
        +backend_name
        +supports_vector
        +get_all_tenants_snapshot()
        +search_similar_tenants(vec)
        +cache_get() / cache_put()
    }
    class SessionStore {
        +ttl_s = 1800
        +get(session_id)
        +update(session_id, ...)
    }
    class OllamaClient {
        +enabled
        +model
        +chat(system, messages)
        +embed(text)
        +understand(text, lang)
    }
    class OpenRouterClient
    class WhisperSTT {
        +transcribe(bytes)
    }
    class OpenRouterSTT
    class F5TTSClient {
        -_voice_id
        +synthesize(text)
    }
    class KokoroTTS {
        +available
        +synthesize(text)
    }

    GrandQuartierKioskTools *-- ContentDB
    GrandQuartierKioskTools *-- SessionStore
    GrandQuartierKioskTools *-- OllamaClient : llm
    GrandQuartierKioskTools *-- WhisperSTT : stt
    GrandQuartierKioskTools *-- F5TTSClient : tts
    GrandQuartierKioskTools *-- KokoroTTS : tts_en
    SessionStore --> ContentDB : persists turns
    OpenRouterClient --|> OllamaClient
    OpenRouterSTT ..|> WhisperSTT : same duck type
    ContentDB o-- SqliteBackend
    ContentDB o-- PostgresBackend
```

`OpenRouterClient` subclasses `OllamaClient` so the cloud path inherits the prompt building and
answer sanitising rather than restating them. `OpenRouterSTT` shares no base class with
`WhisperSTT` — they simply expose the same `transcribe()`, which is all the caller uses.
`ContentDB` holds a backend object rather than subclassing, because the SQL is shared and only
the dialect differs.

---

## 5. A request through the layers

Same request, viewed as layer crossings rather than as features. Note where the process can
stop early — two of the three exits never reach a model at all.

```mermaid
sequenceDiagram
    participant B as Browser
    participant T as Transport
    participant O as Orchestration
    participant D as Decision
    participant S as Storage
    participant M as Model clients

    B->>T: POST /api/ask
    T->>O: AskRequest, validated
    O->>O: detect_language, segment Thai
    O->>D: classify_intent

    alt canned or locked answer
        D-->>T: answer text, 13-23 ms
        Note over D,T: greeting, promotions overview, festivals -- no model touched
    else needs facts
        D->>S: tenants, promotions, products, graph
        S-->>D: rows
        opt semantic query
            D->>M: embed(query)
            M-->>D: vector
            D->>S: pgvector or numpy cosine
        end
        D->>D: score, apply confidence gate, Dijkstra
        alt below MIN_ASK_SCORE
            D-->>T: polite refusal
        else confident
            D->>O: tool_payload -- the facts
            O->>S: answer cache lookup
            alt cache hit
                S-->>O: previous phrasing
            else miss
                O->>M: chat(system, payload)
                M-->>O: phrased sentence
                O->>S: cache it
            end
            O-->>T: answer, places, route, action
        end
    end
    T-->>B: JSON
    O->>S: log the turn
```

---

## 6. Extension points

Every model and storage dependency sits behind a factory and an environment variable. **No
calling code branches on which provider is active** — that rule is what makes the cloud path
and the local path interchangeable without a second code path to keep in sync.

```mermaid
flowchart LR
    subgraph SW["Selected by environment variable"]
        direction TB
        E1["MUKUJO_KIOSK_LLM_PROVIDER"]
        E2["MUKUJO_KIOSK_STT_PROVIDER"]
        E3["MUKUJO_KIOSK_DATABASE_URL"]
        E4["MUKUJO_KIOSK_USE_TTS / USE_STT<br/>USE_OLLAMA / USE_EMBEDDINGS"]
    end

    subgraph FACT["Factories"]
        direction TB
        F1["make_llm_client()"]
        F2["make_stt_client()"]
        F3["ContentDB()"]
    end

    subgraph IMPL["Implementations"]
        direction TB
        I1["OllamaClient · OpenRouterClient"]
        I2["WhisperSTT · OpenRouterSTT"]
        I3["_SqliteBackend · _PostgresBackend"]
        I4["F5TTSClient (th) · KokoroTTS (en)<br/><i>chosen by answer language, not config</i>"]
    end

    E1 --> F1 --> I1
    E2 --> F2 --> I2
    E3 --> F3 --> I3
    E4 -.->|"on / off only"| I4

    LOCKED["<b>Not pluggable, on purpose</b><br/>bge-m3 embeddings — an index built with one model<br/>cannot be compared against vectors from another,<br/>so swapping it means rebuilding all 100 vectors"]
```

Adding a provider means one class exposing the same methods plus one line in the factory.
Nothing above it changes.

---

## 7. Data stores and artefacts

Three categories, and the distinction matters for what belongs in version control.

```mermaid
flowchart TB
    subgraph AUTH["Authored by hand — the source of truth"]
        direction LR
        A1["config/kiosk_language.json<br/>intents · synonyms · aliases · canned answers<br/>spoken-form rewrites"]
        A2["manual_routes/walkways3.shp<br/><i>drawn in QGIS</i>"]
        A3["scripts/mock_catalog.py<br/>tenants · promotions · events · products"]
    end

    subgraph GEN["Generated — reproducible from the above"]
        direction LR
        G1["data_routing/routing_nodes.geojson<br/>routing_edges.geojson<br/>832 nodes · 867 edges"]
        G2["data_processed/*.geojson<br/>units · corridors · pois · levels"]
        G3["data_processed/mock_venue_directory.json<br/>100 tenants"]
        G4["data_processed/tenant_embeddings.npy<br/>+ _ids.json · bge-m3 · 1024 dims"]
    end

    subgraph LIVE["Runtime state — gitignored"]
        direction LR
        R1[("data_processed/mukujo_content.db<br/>content + sessions + analytics + answer cache")]
        R2["tmp/kiosk_tts_cache/<br/>max 500 wav files"]
        R3["outputs/<br/>charts · decks · diagram images"]
    end

    A2 --> G1
    A2 --> G2
    A3 --> G3
    G3 --> G4
    G3 --> R1
    A3 --> R1
    A1 -.->|"read at import,<br/>never written"| R1

    WARN["The database mixes content with real visitor sessions,<br/>so it is gitignored and self-seeds on first boot<br/>via seed_if_empty()"]
    R1 -.- WARN
```

---

## 8. Frontend structure

No bundler, no framework CLI, no build step. Vue and Three.js are vendored as files, which is
what lets the kiosk run with no internet at all.

```mermaid
flowchart TB
    subgraph PAGES["Entry pages"]
        direction LR
        P1["kiosk.html<br/><i>the product</i>"]
        P2["mobile-route.html<br/><i>QR hand-off</i>"]
        P3["admin.html<br/><i>analytics</i>"]
        P4["index.html · view25d.html<br/><i>earlier prototypes</i>"]
    end

    subgraph MODULES["Modules"]
        direction LR
        M1["kiosk-vue.js · 1351 lines<br/>screens · voice queue · attract mode<br/>session lifetime · follow-up chips"]
        M2["map-renderer.js · 682 lines<br/>Three.js scene, route drawing,<br/>camera fitting"]
        M3["app.js · view25d.js<br/><i>not used by the kiosk</i>"]
    end

    subgraph VENDOR["webapp/vendor — committed, no CDN"]
        direction LR
        V1["vue.global.prod.js"]
        V2["three.module.js + OrbitControls"]
        V3["fonts"]
    end

    P1 --> M1 --> M2
    P1 --> V1
    M2 --> V2
    P4 --> M3 --> V2
    M1 -->|"fetch"| APIC["/api/*"]
    P2 -->|"fetch"| APIC
    P3 -->|"fetch"| APIC
    P1 --> V3
```

`mobile-route.html` and `admin.html` carry their own inline script rather than importing a
module — small enough that a shared module would cost more than it saves, and the phone page
in particular benefits from being one file.

---

## 9. Deployment topologies

```mermaid
flowchart TB
    subgraph T1["A · Local workstation — the demo path"]
        direction TB
        A1["start_kiosk.bat<br/>starts Ollama, F5-TTS, then the API<br/>under a crash watchdog"]
        A2["SQLite + numpy vector index"]
        A3["<b>The only path with Thai voice</b>"]
    end

    subgraph T2["B · Docker compose — the portable path"]
        direction TB
        B1["postgres (pgvector) + api + ollama"]
        B2["PostgreSQL + pgvector"]
        B3["No Thai voice: F5-TTS needs a GPU<br/>and its own torch venv"]
    end

    subgraph T3["C · No GPU at all"]
        direction TB
        C1["OpenRouter for chat and STT"]
        C2["No embeddings — OpenRouter serves none,<br/>so search falls back to keyword + fuzzy"]
        C3["Text only"]
    end

    T1 -.->|"same code, same data,<br/>different wiring"| T2
    T2 -.-> T3
```

The three differ only in environment variables and which processes are running. That is the
payoff of section 6: one code path, three deployments, and the test suite passes against both
database backends with identical retrieval ranking.

---

## Keeping this file honest

| If you change | Update diagram |
| --- | --- |
| Imports between modules in `scripts/` | 3 |
| A class in the API, DB, LLM or voice layer | 4 |
| An environment variable or factory | 6 |
| A generated data artefact | 7 |
| A `webapp/` page or module | 8 |
| `docker-compose.yml` or `start_kiosk.ps1` | 1, 9 |

Regenerate the import graph rather than editing diagram 3 from memory:

```bash
python -X utf8 -c "import ast,pathlib;own={p.stem for p in pathlib.Path('scripts').glob('*.py')};[print(p.stem,'->',sorted({(n.module or '').split('.')[0] for n in ast.walk(ast.parse(p.read_text(encoding='utf-8'))) if isinstance(n,ast.ImportFrom)} & own)) for p in sorted(pathlib.Path('scripts').glob('*.py'))]"
```
