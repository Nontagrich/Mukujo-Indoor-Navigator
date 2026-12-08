# Data Platform Plan — PostgreSQL, RAG, and Vector Search for Mukujo

Date: 2026-07-07
Question being answered: *should the data workflow use PostgreSQL, RAG, or a vector
database — and if so, where and when?*

## TL;DR decision table

| Technology | Verdict | When | What it solves here |
| --- | --- | --- | --- |
| **Vector (embedding) search** | ✅ **Yes — now** | Phase 1, no new infra | Kills the manual-synonym treadmill; understands "ของขวัญวันเกิดให้แฟน" without a keyword ever being written |
| **RAG over venue knowledge** | ✅ Yes — when real FAQ/policy content exists | Phase 2 | Long-tail venue questions (parking rates, lost & found, stroller rental, membership) that canned `venue_info` can't cover |
| **PostgreSQL (+ pgvector)** | ✅ Yes — but only at production | Phase 3 | Live tenant/promo updates, multi-kiosk, analytics. **Not** for the prototype — JSON in git is a feature, not a limitation, at 100 tenants |
| Dedicated vector DB (Qdrant/Chroma/Pinecone) | ❌ No | — | At 100–10,000 tenants a numpy matrix or pgvector does the same job with zero extra moving parts |
| RAG for **routes or tenant facts** | ❌ Never | — | Routes come from the graph, hours/promos from the directory — retrieval must never make these "fuzzy" |

## Why: what today's stack actually struggles with

Current search = alias map + Levenshtein fuzzy + pythainlp tokens over
`mock_venue_directory.json`. It is precise for **names** ("sefora" → Sephora) but has
**zero semantic recall**: every intent-style query works only because we hand-added a synonym
(หิว→food, แซลมอน→sushi, ของขวัญ→kids…). Each new phrasing a visitor invents is a config edit.
That treadmill is the real problem Postgres/RAG/vector talk is pointing at — and only the
vector part solves it.

**Measured on this machine (2026-07-07, bge-m3 already in Ollama):**
- Query "อยากซื้อของขวัญวันเกิดให้แฟนผู้หญิง" vs 5 tenant cards → ranks perfume/candles (0.508)
  > women's fashion (0.452) > toys > optical > sushi (0.307). Correct order, no synonyms.
- Warm single-query embed: **0.17 s** (1024-dim, GPU).
- Caveat found: bge-m3 (1.2 GB) and qwen3:4b can evict each other when VRAM is tight —
  Phase 1 must verify co-residency (whole stack ≈ 7.4 GB of 8 GB) and fall back to CPU
  embedding for the query path if needed (single short query on CPU is still ~0.2–0.4 s).

## Target architecture: three data planes

```
┌── RELATIONAL PLANE ────────────┐  exact facts: tenants, hours, promotions,
│ now:  mock_venue_directory.json│  activities, categories
│ prod: PostgreSQL               │  → answers are quoted verbatim, never retrieved fuzzily
├── VECTOR PLANE ────────────────┤  meaning: tenant semantic cards + FAQ chunks
│ now:  precomputed .npy matrix  │  → recall for intent-style queries and RAG
│       + bge-m3 query embed     │
│ prod: pgvector (same Postgres) │
├── GRAPH PLANE ─────────────────┤  space: routing nodes/edges (Dijkstra)
│ now & prod: GeoJSON, in-memory │  → NEVER replaced by any retrieval technology
└────────────────────────────────┘
```

The LLM keeps its one job: phrase whatever the planes return. RAG only widens **what can be
retrieved**, not what the model may invent.

## Phase 1 — Semantic tenant search (hybrid retrieval), no new infrastructure

1. **Offline** (extend `generate_mock_directory.py` or a new `build_embeddings.py`):
   per tenant, build one "semantic card" — `name_th name_en category subcategory
   description_th description_en keywords zone` — embed all 100 with bge-m3, save
   `data_processed/tenant_embeddings.npy` + id index. Rebuild whenever the directory changes
   (seconds).
2. **Runtime** (`search_poi`): embed the query (0.17 s warm), cosine against the matrix
   (instant at this scale), then **fuse scores**: exact/alias match still wins outright
   (misspelled names must keep working), fuzzy and vector scores combine for the rest.
   Keep the `MIN_ASK_SCORE`-style confidence gate — a low best-cosine (off-topic question)
   must still produce the polite "can't help", not the least-bad shop.
3. **Latency budget**: only intent-style queries need the vector path; name-like queries
   (short, high fuzzy score) can skip it. Canned intents are untouched.
4. **Tests**: the existing scenario matrix reruns green; new cases pin semantic wins
   ("ของขวัญวันเกิดแฟน" → gift-ish shops, "อยากได้รองเท้าวิ่ง" → sports) **and** pin that
   "sefora" still resolves by fuzzy, LLM off throughout.
5. **Cleanup payoff**: the hand-grown `query_synonyms` list stops growing (existing entries
   stay as cheap exact boosts).

## Phase 2 — RAG for venue knowledge (FAQ/policies)

1. **Corpus**: markdown files per topic (`knowledge/parking.md`, `lost_found.md`, …),
   TH+EN sections — real venue content, versioned in git like everything else.
2. **Offline**: chunk (~300–500 chars, by heading), embed with bge-m3, store alongside the
   tenant matrix.
3. **Runtime**: extend the existing `venue_info` fallback — if no canned fact matches,
   retrieve top-k chunks; if best score clears a threshold, pass chunks as `tool_result`
   to the **same grounded prompt** ("answer only from tool_result") — the existing
   architecture already prevents hallucination; below threshold → existing polite no-match.
4. **Scope guard**: RAG serves *informational* answers only. Intent classification keeps
   route/tenant/promotion questions on their deterministic paths ahead of it.

## Phase 3 — PostgreSQL + pgvector (production trigger, not before)

Adopt when any of these become true: real tenant CMS feed (nightly ETL), >1 kiosk sharing a
backend, promotions with validity windows, or analytics requirements.

- One PostgreSQL instance with **pgvector** replaces both the JSON directory *and* the
  Phase 1/2 embedding files — relational + vector in one system, no separate vector DB.
- Schema mirrors today's JSON (tenants, promotions, activities, knowledge_chunks +
  `embedding vector(1024)`); the API's tool layer swaps its loader, everything above it
  (intents, actions, LLM, tests) is untouched.
- Route graph **stays** file-based/in-memory (832 nodes — a DB adds nothing but latency);
  PostGIS only if multi-floor spatial queries appear later.
- Sessions stay in-process; Redis only if kiosks share a backend.

## Explicitly rejected

- **Dedicated vector DB now**: 100 vectors × 1024 dims = a 400 KB numpy matrix. Qdrant/Chroma
  would be pure operational overhead; even at 10k tenants brute-force cosine is <5 ms.
- **RAG-ing the tenant directory**: hours and promotions must be exact; retrieval belongs in
  *finding* the tenant (Phase 1), the *facts* stay relational.
- **LLM-generated SQL / agentic retrieval**: the deterministic tool layer is the product's
  trust story; keep it.

## Results (fill in after execution)

- [x] **Phase 1** (2026-07-09, see `AI_CONCIERGE_UPGRADE_PLAN.md` for the full build/verify
      writeup): hybrid search live behind `MUKUJO_KIOSK_USE_EMBEDDINGS=1`;
      `scripts/build_embeddings.py` built the 100-tenant index in one run against local
      Ollama with no errors. Threshold calibration needed one correction from this doc's
      draft numbers: off-topic queries ("สอบถามเรื่องภาษี") still land ~0.40-0.45 cosine, not
      cleanly separated from relevant queries (~0.44-0.60) — fixed by scaling the semantic
      contribution so it must clear `MIN_ASK_SCORE` on its own, not by raising the raw cosine
      floor. Scenario matrix: existing 108 tests + 10 new ones, all green (118 total).
      Synonym list: left as-is, not actively pruned this pass (still a cheap exact-match
      fast path, no reason to remove working entries). Co-residency check not formally
      re-run this session — no VRAM errors observed across ~10 live queries, but not
      stress-tested under sustained load.
- [ ] Phase 2: corpus ___ topics, retrieval threshold ___, FAQ answers verified
- [ ] Phase 3: planning started (2026-07-20) — trigger was "promotions with validity windows"
      plus wanting to cut LLM latency on repeat questions. Scoped to **SQLite now, Postgres
      still deferred** to the original multi-kiosk/CMS-feed trigger below. Full schema and
      migration steps: see `DATABASE_MIGRATION_PLAN.md`.
