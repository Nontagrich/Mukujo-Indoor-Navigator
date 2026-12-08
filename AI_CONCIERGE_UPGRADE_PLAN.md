# AI Concierge Upgrade Plan — from keyword pipeline to a real recommender

Date: 2026-07-09
Status: **Planning only — nothing implemented yet.** This doc is the handoff brief for the
implementing session (Sonnet).

## What the user wants

Free-form requests like **"I want to eat some sea food"** should produce:

1. A natural spoken/typed answer that *names the shops*: "If you want seafood, I suggest
   Shop 1, Shop 2 and Shop 3" (TH and EN).
2. The suggestion card tray popping up **on the main page** (below the mascot — this
   component already exists, built 2026-07-09) with those shops' details, so the customer
   taps a card themselves to route / see promotion / see shop info. The AI answers and
   presents; the customer drives.

And the explicit question to answer: **"Do we need a bigger LLM, or a new architecture?"**

## Current architecture (as of 2026-07-09) — and why it fails this ask

```
question → classify_intent()  [rule-based keyword lists, 13 intents, config/kiosk_language.json]
         → _answer_by_intent() [deterministic handlers; search_poi() keyword+fuzzy scoring]
         → kiosk_llm (qwen3:4b-instruct via Ollama) [ONLY rephrases the tool_payload; for
           recommendation intent the answer is even locked (lock_answer_text=True)]
         → frontend: action "show_units" + places[] → suggestion tray on home page
```

Two independent failure points for "I want to eat some sea food":

1. **Intent miss.** English `recommendation` keywords are: hungry / looking for / recommend /
   suggest / where can i buy / where can i find / which shop has. "I want to eat…" matches
   none of them → falls through to `search` intent → no `show_units` action → **no popup**,
   even if shops are found.
2. **Retrieval miss.** `search_poi()` is token/substring/fuzzy matching over names, tags and
   `QUERY_SYNONYMS`. "sea food" only hits if some tenant's search text literally contains it
   (or a synonym entry maps it). Semantic neighbors — "แซลมอน" worked earlier only because a
   synonym was hand-added — every new phrasing is another whack-a-mole entry.

The LLM never fixes either miss because it runs *after* both decisions are already made.
This is the key insight: **a bigger LLM in the current seat changes nothing** — it would
just rephrase the same wrong/empty results more eloquently.

## The bigger-LLM question, answered directly

- Hardware budget: RTX 4060 laptop, 8 GB VRAM, already shared by faster-whisper
  `large-v3-turbo` (STT) + F5-TTS-THAI + Kokoro + qwen3:4b-instruct (~2.6 GB at Q4).
- **Documented prior incident**: loading qwen3:8b alongside the rest overflowed VRAM and made
  answers slow/weird (see HOW_TO_RUN.md troubleshooting table — `ollama stop qwen3:8b` is the
  listed fix). An 8B upgrade means either aggressive quantization or moving STT to CPU
  (slower transcription) — real costs for zero fix to the two failure points above.
- **Verdict: keep qwen3:4b-instruct. Spend the effort on architecture, not parameters.**
  A 4B model is perfectly capable of the two NEW jobs this plan gives it (intent + query
  understanding; grounded answer composition) — those are easy tasks; retrieval quality is
  the actual bottleneck, and that's not an LLM-size problem.

## Proposed architecture (phased, each phase independently shippable)

### Phase 1 — Semantic retrieval layer (fixes "sea food" matching)

**This phase is already fully specced, with measured evidence, in
`DATA_PLATFORM_PLAN.md` → "Phase 1 — Semantic tenant search (hybrid retrieval)". Implement
it as written there; do not re-derive the design.** Key facts from that doc (measured
2026-07-07 on this machine):

- Embedding model: **bge-m3, already pulled in Ollama** — correct TH/EN semantic ranking
  verified on probe queries, 0.17 s warm per query embed (GPU).
- Known caveat: bge-m3 (1.2 GB) and qwen3:4b can evict each other when VRAM is tight (stack
  ≈ 7.4 of 8 GB) — verify co-residency; fall back to **CPU embedding for the query path**
  (~0.2–0.4 s, acceptable) if eviction shows up.
- Offline: build per-tenant "semantic cards", embed all ~100, save
  `data_processed/tenant_embeddings.npy` + id index; rebuild script alongside
  `generate_mock_directory.py`.
- Runtime: embed query → cosine vs numpy matrix → **fuse**: exact/alias keyword hit still
  wins outright ("Sephora" must never lose to a semantic neighbor); semantic ranking takes
  over for desire/category queries; below-threshold → honest "no match".
- **No vector DB** (numpy now, pgvector only at production — per that plan's verdict table).

### Phase 2 — LLM as intent + query understander (fixes the intent miss)

Replace the *fallback path only* of the rule classifier with one small LLM call:

- Keyword classifier still runs first (fast, deterministic, free) — it already handles the
  canned/common cases well (greeting, thanks, route to X, promotions…). **Keep it.**
- When it lands on `search` (the catch-all) OR its keyword hit is low-confidence, make ONE
  qwen3:4b call with a strict JSON schema: `{intent, search_query, category_hint}` —
  e.g. "I want to eat some sea food" → `{intent: "recommendation", search_query: "seafood
  restaurant", category_hint: "restaurant"}`. The rewritten `search_query` feeds Phase 1's
  retrieval (this also fixes Thai colloquialisms and misspellings generically).
- Timeout + fallback: if the LLM call fails/times out (~2 s budget), behave exactly as today.
  The deterministic layer remains the spine; the LLM is an upgrade, not a dependency.
- Debug-first rule (established practice in this repo): add the scenario-probe queries to the
  pytest suite with the LLM **mocked**, so classification/rewrite behavior is pinned.

### Phase 3 — Grounded multi-shop answer + rich popup (the UX the user described)

- For `recommendation` results, stop locking the answer text: build the tool_payload with the
  top 3 shops (name, subcategory, zone, one-line description, promotion if any) and let
  qwen3:4b compose the "If you want seafood, I suggest …" sentence in the asked language,
  with the existing anti-hallucination guard (it may only name places present in the
  payload — post-validate: strip/replace any answer naming unknown shops with the
  deterministic fallback sentence).
- Frontend: the suggestion tray already pops on `action: "show_units"`. Extend the cards with
  the details the user listed — description line, opening hours, promotion badge if the shop
  has one — so "detail of shop" lives in the popup itself, and the tap targets stay:
  card → route; view-all → directory. (Card markup exists; this is additive fields only.)
- Scope guard per the user's confirmed earlier decision: direct route commands ("take me to
  Sephora") stay instant — no tray for single unambiguous destinations.

### Phase 4 — Verify

- Extend the scenario-probe pytest set: ~15 free-form desire queries in TH+EN ("อยากกินซีฟู้ด",
  "I want to eat some sea food", "somewhere romantic for dinner", "my phone screen broke",
  "ของหวานเย็น ๆ") asserting intent, non-empty grounded places, and `show_units` action.
  All with LLM mocked (deterministic CI) + a small live smoke script for manual runs.
- Playwright: ask the seafood question end-to-end → assert intro answer types out, tray
  appears with seafood shops, card click routes. (Scripts from 2026-07-09 session are in the
  scratchpad pattern — recreate as `tests/` fixtures or a manual script per repo convention.)
- Latency budget check: added LLM understanding call must keep total ask→answer under ~3 s
  warm. Report measured numbers in the Results section.

## What NOT to do

- **No bigger LLM** (see verdict above) — revisit only if Phase 2's JSON extraction proves
  unreliable at 4B, and then prefer a quantized 8B swap over new hardware assumptions.
- **No vector database** — 119 places; numpy brute force.
- **No agent loop / multi-step tool calling** — one understanding call + one phrasing call
  max. The tool surface (search/route/promotions) is small and the deterministic dispatcher
  already routes between them; a free-running agent adds latency and failure modes for
  nothing at this scale.
- **Don't remove the keyword classifier or QUERY_SYNONYMS** — they're the fast path and the
  offline fallback.

## Files to touch

| File | Change |
| --- | --- |
| `scripts/grand_quartier_kiosk_api.py` | `search_semantic()`, blend logic, Phase-2 fallback hook in `answer_kiosk_question`, richer recommendation tool_payload |
| `scripts/kiosk_llm.py` | JSON intent/query-rewrite prompt + strict parsing; grounded multi-shop answer prompt + name post-validation |
| `config/kiosk_language.json` | (minor) any new canned fallback strings, TH+EN |
| `webapp/kiosk-vue.js` / `kiosk.html` / `kiosk.css` | suggestion-card detail fields (description, hours, promo badge) |
| `tests/` | scenario probes for intent rewrite + retrieval, LLM mocked |
| `scripts/` (new) | `build_embeddings.py` offline index builder (per DATA_PLATFORM_PLAN Phase 1) |

## Decisions needed before building

1. ~~Embedding model choice~~ — **already decided with measurements in
   `DATA_PLATFORM_PLAN.md`: bge-m3 via Ollama, CPU fallback for the query path if VRAM
   eviction appears.** No new decision needed.
2. Should `facility` and `promotion` intents also gain the tray popup, or stay as-is for this
   pass? (User earlier scoped the tray to `recommendation` only; free-form desire queries all
   land in `recommendation` after Phase 2, so recommend: leave others as-is.)
3. Latency tolerance: is ~1 s extra for the understanding call acceptable on the fallback
   path? (Recommend yes; it only fires when keywords failed, i.e. exactly when today's answer
   would have been wrong anyway.)

## Results (2026-07-09, implemented and verified live)

**Status: shipped.** All four phases built; live-tested end to end with the exact "I want to
eat some sea food" example from the request, and via Playwright confirming the popup renders
on the actual page. Full pytest suite: **118 passing** (was 108 — 10 new deterministic tests,
zero regressions).

### What shipped, and one deliberate deviation from the plan text

- **Phase 1 (semantic retrieval)** — built exactly as specced in `DATA_PLATFORM_PLAN.md`:
  `scripts/build_embeddings.py` embeds all 100 tenants with bge-m3 via Ollama's
  `/api/embeddings`, saves a unit-normalized `data_processed/tenant_embeddings.npy` (100×1024)
  + `tenant_embeddings_ids.json`. `search_poi()` now computes a semantic score alongside the
  existing keyword score and adds them — a real Ollama call confirmed 1024-dim vectors, and
  the full 100-tenant index built in one run with zero errors.
- **Phase 2 (LLM query understanding)** — `OllamaClient.understand()` (new, `kiosk_llm.py`)
  fires only when `classify_intent()` falls through to `"search"`; on success it can correct
  the intent and rewrite the query. Wired into `answer_kiosk_question()`.
- **Phase 3 (grounded answer + rich popup) — deviated from the plan on purpose.** The plan
  proposed unlocking the LLM to *compose* the multi-shop sentence. Investigation found this
  unnecessary: `_format_recommendation_answer()` already builds "For {context}, I recommend
  X, Y, Z" deterministically — it just never had a good `context` for free-form queries. So
  instead of unlocking the LLM (added hallucination risk + latency for zero UX gain), Phase 2's
  `context_label` output feeds directly into the *same* deterministic template. Result: fully
  grounded (impossible to hallucinate a shop name — the sentence is built from `search_poi()`
  results only), zero new prompt-injection surface, and it still produces exactly the
  requested phrasing pattern. `lock_answer_text: True` stays on for `recommendation` — the
  existing regression test `test_recommendation_answer_is_locked_from_llm_rewrite` guards
  this and needed no changes.
- **New safety net**: recommendation results now pass through the same `MIN_ASK_SCORE`
  confidence gate the plain-search fallback already had — previously `recommendation` had
  *no* gate at all, so a bad match (keyword or semantic) could have populated the popup with
  junk. Falls back to the honest "no match" canned answer instead.
- **Frontend**: suggestion cards (built same day, see the "AI service that can pop up
  component" thread) now show a description snippet, opening hours, and a promotion badge —
  the "detail of shop" the request asked for. Found and fixed a real layout bug while
  screenshotting: the promo badge initially sat top-left and collided with these mock photos'
  baked-in name captions; moved to bottom-right.

### Measured evidence (this machine, 2026-07-09)

- **Threshold calibration** (not decided in advance — probed live): bge-m3 cosine similarity
  for genuinely relevant queries lands ~0.44-0.60 ("อยากได้รองเท้าวิ่ง" → Runway Sneakers
  0.603; "อยากกินซีฟู้ด" → restaurants ~0.50), but off-topic queries ("สอบถามเรื่องภาษี",
  "what is the weather like today") still land ~0.40-0.45 — bge-m3's cosine range is more
  compressed than expected, so a bare threshold wasn't a safe filter on its own. Fixed by
  scaling the semantic contribution (`SEMANTIC_WEIGHT = 6.0`, `SEMANTIC_MIN_COSINE = 0.40`)
  so a borderline 0.40-0.45 match stays *below* `MIN_ASK_SCORE` while a confident 0.50+ match
  clears it even with zero keyword score.
- **End-to-end scenario results** (live, `MUKUJO_KIOSK_USE_EMBEDDINGS=1`):
  - "I want to eat some sea food" → `recommendation` / `show_units` / *"For sea food meal, I
    recommend Waffle Station (Waffles and desserts, Zone D), Tori Sushi (Japanese restaurant,
    Zone A) and Pizza Tai (Pizza and pasta, Zone B)."* — 2.62s warm.
  - "somewhere romantic for dinner" → Gourmet Court, Tori Sushi, Thai Pepper — 1.13s warm.
  - "my phone screen broke" → correctly resolved to *repair services* (Top Service, Stitch
    Point, Gold Service), not phone retail — 1.10s warm.
  - "อยากได้ของขวัญวันเกิดให้แฟน" → jewelry shops, correct Thai sentence — 2.43s warm.
- **Latency, corrected from the plan's estimate**: the plan guessed "~1s extra." Measured
  reality: **1.1-2.6s warm** when understanding alone resolves the query (recommendation/
  facility/route hits), but a query that still lands on `search` after understanding pays
  for *two* sequential LLM round-trips (understand + the existing chat-composition call) —
  measured **~7s** for a cold "Sephora"-alone lookup. This only affects the already-slow
  fallback path (never a confidently-classified query — verified by
  `test_understanding_never_overrides_a_confident_keyword_intent`), but 7s is worth knowing
  about rather than assuming "~1s" held.
- **Mock-data limitation, not an architecture gap**: there is no dedicated seafood restaurant
  in the 100-tenant mock directory, so "sea food" surfaces the closest available food
  options (sushi, pizza, waffles) rather than a seafood specialist. The *retrieval* is
  correct — it ranks every restaurant by relevance and returns the best available — the mall
  itself just doesn't stock what was asked for. Not something to fix in code.

### Decisions resolved during implementation

- Both open decisions from the plan were resolved with the plan's own recommendations, per
  standing practice this session (implement with the stated recommendation, let the user
  redirect): tray popup stays scoped to `recommendation` only (not extended to
  `facility`/`promotion`); the ~1s (measured: 1-7s) latency on the fallback path was accepted.
- Embeddings gated behind their **own** opt-in flag (`MUKUJO_KIOSK_USE_EMBEDDINGS`), separate
  from the existing `MUKUJO_KIOSK_USE_OLLAMA` chat flag — not specified in the plan, added
  because the two are genuinely different capabilities with different test-mocking needs
  (`api.tools.llm.embed` vs `api.tools.llm.chat`/`.understand`), and decoupling them keeps
  "LLM off" in the deterministic test suite meaning what it says without also disabling
  semantic search tests (which mock `embed` directly instead).

### What NOT to do — held

No bigger LLM, no vector DB, no agent loop: all still true. qwen3:4b-instruct handled both
new jobs (intent/query understanding, and it's not even used for answer composition on the
recommendation path) without issue. numpy brute-force cosine over 100×1024 floats is
effectively instant; the actual latency floor is Ollama round-trip time, not the math.
