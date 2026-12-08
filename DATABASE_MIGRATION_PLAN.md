# Database Migration Plan — real tables for Events, Promotions, Unit Detail

Date: 2026-07-20
Status: planning (not started)
Relation to prior work: this is the detailed execution plan for **Phase 3** of
`DATA_PLATFORM_PLAN.md` ("PostgreSQL... production trigger, not before"). That doc deferred a
real database until a concrete trigger showed up. Two now have: promotions/events have no real
validity dates (just display strings like "เสาร์-อาทิตย์นี้ 14:00-16:00 น."), and every
non-canned answer pays a full Ollama round-trip even when the same question was just asked by
the last visitor. Both are exactly what a relational store fixes — see "Why now" below.

## TL;DR

| Change | Verdict |
| --- | --- |
| Replace `mock_venue_directory.json` tenants + hardcoded `activities`/`venue_info` with real tables | ✅ Do now |
| Engine: **SQLite**, not PostgreSQL | ✅ Do now — see "Why SQLite, not Postgres yet" |
| Add an `answer_cache` table so repeat questions skip the LLM | ✅ Do now — the actual speed lever |
| Give promotions/events real `starts_at`/`ends_at` instead of display strings | ✅ Do now |
| Move routing graph (nodes/edges/geometry) into the DB | ❌ No — stays GeoJSON/in-memory, unchanged from `DATA_PLATFORM_PLAN.md`'s decision |
| Move tenant embeddings into the DB | ❌ Not this phase — 100-tenant numpy matrix is still <5ms; revisit only if the directory grows an order of magnitude |
| PostgreSQL / multi-kiosk / pgvector | ❌ Not this phase — stays the Phase-3b trigger (real CMS feed, >1 kiosk sharing a backend) |

## Why now

Three concrete pains exist today, all traceable to flat files:

1. **Events/promotions have no real time.** `_answer_activities` always returns the same
   first 4 entries from a hardcoded list in `kiosk_language.json` — "เสาร์-อาทิตย์นี้" is a
   string, not a date, so the kiosk cannot tell a Tuesday visitor that the weekend workshop
   isn't on today. Same for `promotion_th`/`promotion_en`: one static string per shop, no
   start/end, no way to schedule a promotion in advance or let it expire automatically.
2. **Every "phrase this for me" answer re-pays the LLM, even for repeat questions.**
   `_compose_llm_answer` (`scripts/grand_quartier_kiosk_api.py:1417`) calls Ollama for every
   intent that isn't `lock_answer_text` — tenant info, facility, search, unlocked
   recommendations. At a kiosk, the same handful of questions repeat constantly across
   different visitors ("ร้านกาแฟอยู่ไหน", "ห้องน้ำอยู่ไหน", "Sephora เปิดกี่โมง") — none of
   that repetition is currently captured anywhere.
3. **Editing content means hand-editing a 271 KB JSON array.** Adding a promotion today is a
   manual edit to `mock_venue_directory.json` with no validation, no history, and no way for
   a non-engineer to do it.

## Why SQLite, not PostgreSQL yet

`DATA_PLATFORM_PLAN.md` named Postgres as the eventual target, gated on: *"real tenant CMS
feed, >1 kiosk sharing a backend, promotions with validity windows, or analytics
requirements."* Validity windows are now in scope — but that's a **schema** need, not a
**server** need. Everything below (tables, indices, date-range queries, an answer cache) works
identically in SQLite, which keeps the property this project has consistently valued: zero
extra infrastructure, single file, fully offline, trivial to back up or hand to someone else.
Standing up a Postgres service on the kiosk box buys nothing at 100 tenants and one backend
process — it's overhead in search of a problem we don't have yet.

The schema is written in portable SQL (no SQLite-only syntax beyond `AUTOINCREMENT`) and all
access goes through a repository module (`scripts/content_db.py`), so the actual Phase-3b
Postgres cutover later is a driver swap behind that module, not a rewrite — the multi-kiosk /
CMS-feed trigger from `DATA_PLATFORM_PLAN.md` still applies unchanged.

## How this actually speeds up the LLM (mechanism, not magic)

Being precise about what a database can and cannot do here, since it's easy to oversell:

- **The DB does not make Ollama generate tokens faster.** Decode speed is a model/hardware
  question, already covered in `AI_BENCHMARK_REPORT.md` (qwen3:4b-instruct ≈ 74.8 tok/s). A
  database changes nothing about that number.
- **What it does do is avoid calling the LLM at all when the answer is already known**, via
  two separate mechanisms:
  1. **Answer cache** (new): a cache hit returns in <10ms from SQLite instead of ~0.5–2s
     through Ollama. This is the actual win, and it's large precisely because kiosk queries
     are so repetitive (same shop-hours/promo/facility questions, over and over, from
     different visitors).
  2. **Widen the deterministic `lock_answer_text` fast path** that already exists and already
     skips the LLM entirely for promotion-overview and activity-list answers today. With real
     `starts_at`/`ends_at` columns, more intents (a specific shop's *current* promotion, "what's
     on today") become a templated sentence built straight from a SQL row — no LLM call needed,
     same mechanism, just applied to more cases as the data gets structured enough to support it.
- **Indexed filtering replaces linear Python scans.** Today, "what promotions are active"
  or "what's happening this weekend" would require iterating every tenant/activity in Python.
  A `WHERE starts_at <= :now AND ends_at >= :now` with an index does the same job in
  microseconds. Honest caveat: at 100 tenants this isn't the current bottleneck — it matters
  more as content grows, and it's free once the schema exists anyway.

## Target schema

All new tables live in one SQLite file, `data_processed/mukujo_content.db`. Column list is
deliberately flat — array-like fields (`services`, `tags`, `aliases_th`, `images`, …) stay as
JSON-encoded TEXT columns rather than exploding into child tables, because they're always read
and written as a whole unit and never filtered by individual element. Revisit only if a real
query need (e.g. "find all shops tagged X") shows up.

```sql
-- Business/content data for a routable unit. unit_id matches the id already used in
-- units.geojson/routing — this table does NOT replace geometry, only joins onto it by id,
-- exactly like _apply_mock_directory() does today with the JSON array.
CREATE TABLE tenants (
    unit_id            TEXT PRIMARY KEY,
    display_name       TEXT NOT NULL,
    name_th            TEXT,
    name_en            TEXT,
    pronunciation_th   TEXT,
    category           TEXT,
    subcategory_th     TEXT,
    subcategory_en     TEXT,
    floor              TEXT,
    zone               TEXT,
    opening_hours      TEXT,
    description_th     TEXT,
    description_en     TEXT,
    services_json      TEXT,   -- JSON array
    tags_json          TEXT,   -- JSON array
    aliases_th_json     TEXT,  -- JSON array
    aliases_en_json     TEXT,  -- JSON array
    search_keywords_json TEXT, -- JSON array
    images_json        TEXT,   -- JSON array
    image_note         TEXT,
    route_enabled      INTEGER NOT NULL DEFAULT 1,
    mock_status        TEXT,
    updated_at         TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_tenants_category ON tenants(category);

-- One row per promotion, date-bounded. Replaces the single promotion_th/promotion_en
-- string per tenant — a shop can now have a scheduled future promo and an expired past one
-- without deleting history.
CREATE TABLE promotions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id       TEXT NOT NULL REFERENCES tenants(unit_id),
    text_th       TEXT NOT NULL,
    text_en       TEXT NOT NULL,
    starts_at     TEXT,   -- NULL = always-on (matches today's demo data)
    ends_at       TEXT,   -- NULL = no expiry
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_promotions_unit ON promotions(unit_id);
CREATE INDEX idx_promotions_window ON promotions(starts_at, ends_at);

-- Replaces the hardcoded "activities" array in kiosk_language.json. unit_id is nullable —
-- most demo events (mini concert, craft market) aren't tied to one shop.
CREATE TABLE events (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id          TEXT REFERENCES tenants(unit_id),
    name_th          TEXT NOT NULL,
    name_en          TEXT NOT NULL,
    where_th         TEXT NOT NULL,
    where_en         TEXT NOT NULL,
    starts_at        TEXT NOT NULL,
    ends_at          TEXT NOT NULL,
    recurrence_rule  TEXT,   -- free text for now, e.g. "weekly:sat,sun" — no RRULE parser yet
    image            TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at       TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_events_window ON events(starts_at, ends_at);

-- Replaces the hardcoded VENUE_INFO dict (mall hours, parking, wifi, contact). Editable
-- without a code deploy once there's an admin surface.
CREATE TABLE venue_info (
    topic        TEXT PRIMARY KEY,   -- 'hours' | 'parking' | 'wifi' | 'contact' | 'default'
    answer_th    TEXT NOT NULL,
    answer_en    TEXT NOT NULL,
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- The actual speed mechanism. cache_key encodes intent + resolved entity id (or normalized
-- query) + language + data_version, so a cache entry is naturally invalidated by bumping
-- data_version on any tenants/promotions/events/venue_info write — no separate TTL sweep
-- needed, though expires_at is kept as a belt-and-suspenders cap.
CREATE TABLE answer_cache (
    cache_key    TEXT PRIMARY KEY,
    answer_text  TEXT NOT NULL,
    data_version INTEGER NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at   TEXT
);

-- Replaces the in-memory-only SessionStore (scripts/kiosk_llm.py). Today a server crash or
-- restart silently drops every visitor's conversation context; this makes that durable at
-- near-zero cost since writes are already on the request path.
CREATE TABLE sessions (
    session_id      TEXT PRIMARY KEY,
    turns_json      TEXT NOT NULL DEFAULT '[]',
    last_place_ids_json TEXT NOT NULL DEFAULT '[]',
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Replaces analytics/ask_log.jsonl. The admin dashboard (webapp/admin.html) currently
-- re-scans and re-parses the whole JSONL file on every /api/analytics/summary call — a
-- second, independent perf win once this lands, since ts gets an index.
CREATE TABLE analytics_events (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             TEXT NOT NULL DEFAULT (datetime('now')),
    session_id     TEXT,
    question       TEXT,
    intent         TEXT,
    action         TEXT,
    top_place_id   TEXT,
    top_place_name TEXT,
    answered       INTEGER,
    language       TEXT
);
CREATE INDEX idx_analytics_ts ON analytics_events(ts);
```

### What deliberately stays as files (no change)

- **Routing graph & geometry** (`data_routing/*.geojson`, `data_processed/{units,pois,
  walkways,corridors,levels,vertical_connectors}.geojson`) — stays in-memory, per
  `DATA_PLATFORM_PLAN.md`'s existing call: Dijkstra over 832 nodes needs zero database.
- **Tenant embeddings** (`tenant_embeddings.npy` + ids) — stays a numpy matrix. 100 vectors
  is a 400KB brute-force cosine scan in microseconds; a DB or dedicated vector index adds
  nothing at this scale (same reasoning `DATA_PLATFORM_PLAN.md` already used to reject a
  dedicated vector DB).

## Data ownership: DB becomes the source of truth

Once migrated, `tenants`/`promotions`/`events`/`venue_info` are edited in the database, not in
JSON — that's the actual point of this phase (an admin editing a promotion should not touch
code). `mock_venue_directory.json` and the `activities`/`venue_info` blocks in
`kiosk_language.json` become historical/import-only after cutover, kept in git for reference
but no longer read by the running app.

Trade-off, stated plainly: this loses the "JSON in git = human-diffable content" property the
earlier plan liked. Mitigation: add `scripts/export_content_to_json.py` (dump every table back
to a JSON snapshot on demand) so there's still a diffable review artifact before commits or in
CI, without making JSON the live path the app reads from.

## Migration steps

**A. Schema + one-time import**
- `scripts/content_db.py`: connection helper (`sqlite3`, `row_factory = sqlite3.Row`), schema
  DDL as a `schema.sql` applied via `CREATE TABLE IF NOT EXISTS` on startup (no migration
  framework needed yet — one file, additive changes only, matches this project's current
  scale).
- `scripts/migrate_from_json.py`: one-time ETL — reads today's `mock_venue_directory.json`
  (tenants → `tenants` + `promotions`), `kiosk_language.json`'s `activities` (→ `events`) and
  venue-info dict (→ `venue_info`). Run once, commit the resulting `mukujo_content.db`
  (small — same ballpark as the already-committed `tenant_embeddings.npy`).

**B. Repository layer (isolates the blast radius)**
- `ContentRepository` in `scripts/content_db.py` exposing the same shape the code already
  expects: `get_all_tenants()`, `get_tenant(unit_id)`, `get_active_promotions(unit_id=None,
  limit=None)`, `get_active_events(limit=4, now=None)`, `get_venue_info(topic)`.
- `KioskTools._apply_mock_directory`, `search_poi`, `_answer_promotions_overview`,
  `_answer_activities`, `VENUE_INFO` lookups swap their data source to the repository. **Intent
  classification, LLM prompting, route handling, and every existing test's expectations stay
  untouched** — this is a data-source swap behind an interface, not a rewrite of the 128-test
  behavioral surface built up over this project so far.

**C. Answer cache**
- Wrap `_compose_llm_answer` (`scripts/grand_quartier_kiosk_api.py:1417`): before calling
  `self.llm.chat(...)`, compute `cache_key = hash(intent, resolved_entity_id_or_query,
  language, data_version)` and check `answer_cache`. On miss, call the LLM as today, then
  write the row. `data_version` is a single integer bumped by any write to
  `tenants`/`promotions`/`events`/`venue_info` (kept in a tiny `meta` table or just
  `MAX(updated_at)` across content tables) — guarantees a cache entry never outlives the data
  it was generated from.

**D. Sessions + analytics (lower priority, same infra)**
- `SessionStore.get`/`update` (`scripts/kiosk_llm.py:267`) reads/writes the `sessions` table
  instead of the in-process dict — fixes the existing "context lost on crash/restart" gap as
  a side effect.
- `log_ask_turn`/`read_analytics`/`summarize_analytics` write to `analytics_events` instead of
  appending to `ask_log.jsonl`; `webapp/admin.html`'s `/api/analytics/summary` becomes an
  indexed SQL aggregate instead of a full-file parse.

**E. Tests**
- `tests/test_kiosk_api.py` currently re-reads `mock_venue_directory.json` directly to build
  expected fixtures (`tests/test_kiosk_api.py:19-22`) — after cutover this reads from the
  committed `mukujo_content.db` instead (same data, same assertions, different source file).
  No test should need new mocking beyond that source swap; Ollama is already mocked, unaffected.
- Add focused new tests: cache hit skips the mocked LLM call (assert call-count), a promotion
  outside its `starts_at`/`ends_at` window is excluded from the overview, an event today shows
  before one next month.

**F. Deferred / explicitly out of scope this phase**
- PostgreSQL migration — stays gated on the Phase-3b triggers already defined in
  `DATA_PLATFORM_PLAN.md` (real CMS feed, multi-kiosk).
- Embeddings into the DB — revisit only if tenant count grows an order of magnitude.
- An actual admin UI for editing promotions/events (this phase only makes it *possible* via
  direct DB access/scripts; a UI on top is a separate, later piece of work).
- RRULE-style recurrence parsing for events — `recurrence_rule` stays free text for now.

## Risk / rollback

- The repository-layer boundary (step B) means a bad migration can be rolled back by pointing
  `ContentRepository` back at the JSON loader with no changes above that line — the interface
  is identical either way.
- `mukujo_content.db` is a single file: broken migration = restore from git, no server/service
  state to untangle.
- Cutover should happen on a branch, verified against the full 128-test suite plus a live
  Playwright pass (ask a promotion/activity/facility question, confirm identical answers to
  today) before merging.

## Results (2026-07-20 — Phases A-E executed; F still deferred as scoped)

- [x] **Schema + import script landed** (`scripts/content_db.py`, `scripts/migrate_from_json.py`).
      `data_processed/mukujo_content.db` built: 100 tenants, 100 promotions (all always-on —
      faithful migration of the single-string data, no regression), 3 events with real
      `starts_at`/`ends_at` (weekend workshop, Friday concert, daily market — computed
      relative to migration run date), 5 venue_info topics. The pre-existing
      `analytics/ask_log.jsonl` (1069 records) was also backfilled into `analytics_events`
      so switching storage didn't erase history — not in the original plan text, added
      because real accumulated data existed and silently dropping it would've been wrong.
      **Deviation from the plan text above**: this doc originally said commit
      `mukujo_content.db`. In execution, analytics/sessions/answer_cache ended up in the
      *same* file as content — unlike the old JSON-vs-JSONL split, there's no clean way to
      commit "just the content part." Committing the whole file would mean committing real
      visitor queries, exactly what `analytics/` was already gitignored to prevent. Resolved
      by gitignoring `mukujo_content.db*` and making `GrandQuartierKioskTools` self-seed an
      empty DB from the still-tracked JSON on first boot (`migrate_from_json.seed_if_empty`,
      called from `__init__`) — a fresh clone gets identical content automatically, with
      zero manual step, matching this project's existing one-command-launcher standard.
- [x] **Repository layer swapped in**: `GrandQuartierKioskTools` now takes a `ContentDB`;
      `self.mock_directory`/`self.mock_tenants_by_unit` are reconstructed from the DB at
      startup in the exact shape the rest of the class already expected, so
      `_apply_mock_directory`, `search_poi`, `get_directory` etc. needed zero changes.
      `_answer_promotions_overview`, `_answer_promotion` (via `_format_tenant_answer`), and
      `_answer_activities` now query fresh per-request instead of trusting the startup
      snapshot — that's the part that actually needed to be live, not cached.
      `VENUE_INFO`/`ACTIVITIES`/`load_mock_directory`/`MOCK_DIRECTORY` module constants
      removed as dead code once nothing read them anymore.
- [x] **Answer cache live**, scoped to context-free turns (`session["turns"]` empty) so a
      genuine multi-turn follow-up is never served a cached answer that ignores that
      context. `tests/test_kiosk_database.py::test_repeat_question_skips_llm_via_cache`
      proves the mechanism deterministically (mocked LLM, asserted call-count stays at 1
      across two sessions asking the same question) — a live stopwatch comparison was
      attempted but inconclusive: Ollama was itself timing out during verification (11-26s
      for a trivial prompt against qwen3:4b-instruct, no code involved) under simultaneous
      STT+TTS+LLM VRAM pressure on this dev machine, the exact co-residency risk
      `DATA_PLATFORM_PLAN.md` already flagged in Phase 1. Not a regression from this work;
      the LLM-timeout fallback path itself behaved correctly (degraded to the deterministic
      canned answer, `llm_used: false`) while this was happening.
- [x] **Sessions + analytics migrated**. `SessionStore` now delegates to `ContentDB` when
      constructed with one (conversation context survives a restart — closes a real
      pre-existing gap); `scripts/seed_analytics.py` updated to write the DB instead of a
      JSONL file. `webapp/admin.html` needed **no changes** — `summarize_analytics()` still
      takes the same list-of-dicts shape, just now sourced from `analytics_events` instead
      of a JSONL scan; verified live via Playwright (604 questions, 44 sessions, all charts
      rendering).
- [x] **128 → 135 tests, all green**, verified stable across 3 consecutive full runs.
      `tests/conftest.py` added: points the whole suite at a fresh temp DB (seeded from the
      same JSON source) rather than the real demo database, so repeated runs never
      accumulate stale cache/session state — this is what surfaced the one real cross-test
      bug found (see below). 2 pre-existing tests needed fixing, not because behavior
      regressed but because the answer cache made an existing test-design assumption
      (every test call is a cold LLM call) no longer safe to assume:
      `test_llm_composes_answer_when_enabled` and `test_llm_failure_falls_back_to_rules`
      both asked the identical question about the identical tenant — the first now legitimately
      caches a real answer, so the second was hitting that cache instead of exercising the
      failure path it was designed to test. Fixed by pointing the second test at a different
      tenant, with a comment explaining why (this is a real pattern future tests need to stay
      aware of, not a one-off patch).
- [x] **One real bug found and fixed via live smoke-testing before trusting the test suite**:
      the `venue_info` intent handler was copy-pasted from the old
      `VENUE_INFO[language][topic]` nesting and kept reading `facts.get("th"/"en")` — but the
      new DB rows use `answer_th`/`answer_en` keys. Every venue_info question (parking,
      hours, wifi, contact) was silently falling through to the generic "can't help with
      that" answer. No test caught this (none asserted on exact venue_info answer text) —
      caught by directly asking "ที่จอดรถอยู่ไหน" against a live import and noticing the
      answer was wrong, before writing a single test around it.
- [x] `DATA_PLATFORM_PLAN.md` Phase 3 checklist updated to point here.
- [ ] Phase F items remain explicitly deferred, unchanged from the original plan: Postgres
      migration, embeddings into the DB, an admin UI for editing content, RRULE recurrence
      parsing.
