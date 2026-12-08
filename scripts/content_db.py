#!/usr/bin/env python3
"""SQLite-backed content store for Mukujo: tenants, promotions, events, venue FAQ,
sessions, the LLM answer cache, and analytics. See DATABASE_MIGRATION_PLAN.md for the
full design — this module is Phases A-D of that plan.

Routing graph/geometry (GeoJSON) and tenant embeddings (.npy) deliberately stay as
files; only the "content" plane (the stuff an admin would want to edit — tenants,
promotions, events, FAQ) and the operational tables that make repeat answers fast
(cache, sessions, analytics) move here.

Everything goes through one shared connection guarded by a lock. FastAPI runs sync
endpoint functions in a thread pool, so this needs to be as thread-safe as the
in-memory SessionStore it replaces was (that one used the same lock-per-call pattern).
At kiosk QPS (effectively one visitor at a time) a single lock is not a bottleneck.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

try:
    from .kiosk_llm import MAX_HISTORY_TURNS
except ImportError:
    from kiosk_llm import MAX_HISTORY_TURNS

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data_processed" / "mukujo_content.db"
# Overridable so tests can point it at a temp file, same pattern as MUKUJO_KIOSK_ANALYTICS_LOG.
DB_PATH = Path(os.environ.get("MUKUJO_KIOSK_DB_PATH", str(DEFAULT_DB_PATH)))

# PostgreSQL + pgvector is the default: it is what deployment runs, and keeping development on
# a different engine is how a porting bug reaches production unnoticed. `docker compose up -d
# postgres` is the only prerequisite; the host port is 15432 so a machine with its own
# PostgreSQL service does not collide.
#
# Set MUKUJO_KIOSK_DATABASE_URL to an empty string to get the SQLite file back — that is what
# the test suite does, so the suite still needs no container and finishes in under a minute
# while `MUKUJO_KIOSK_DATABASE_URL=postgresql://... pytest tests/` covers this engine.
DEFAULT_DATABASE_URL = "postgresql://mukujo:mukujo@127.0.0.1:15432/mukujo"
DATABASE_URL = os.environ.get("MUKUJO_KIOSK_DATABASE_URL", DEFAULT_DATABASE_URL).strip()

# bge-m3 output width — the pgvector column has to be declared with a fixed dimension.
EMBEDDING_DIM = int(os.environ.get("MUKUJO_KIOSK_EMBED_DIM", 1024))

SESSION_TTL_S = 30 * 60

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tenants (
    unit_id              TEXT PRIMARY KEY,
    display_name         TEXT NOT NULL,
    name_th              TEXT,
    name_en              TEXT,
    pronunciation_th      TEXT,
    category             TEXT,
    subcategory_th        TEXT,
    subcategory_en        TEXT,
    floor                TEXT,
    opening_hours         TEXT,
    description_th        TEXT,
    description_en        TEXT,
    services_json         TEXT NOT NULL DEFAULT '[]',
    tags_json             TEXT NOT NULL DEFAULT '[]',
    aliases_th_json        TEXT NOT NULL DEFAULT '[]',
    aliases_en_json        TEXT NOT NULL DEFAULT '[]',
    search_keywords_json   TEXT NOT NULL DEFAULT '[]',
    images_json           TEXT NOT NULL DEFAULT '[]',
    image_note           TEXT,
    route_enabled         INTEGER NOT NULL DEFAULT 1,
    -- Shop takes part in the ไทยช่วยไทย ("Thai helping Thai") co-payment scheme, so the
    -- visitor pays a reduced share of the listed price. Stored per tenant rather than per
    -- product: a shop joins the scheme, not an individual dish.
    thai_chuay_thai       INTEGER NOT NULL DEFAULT 0,
    mock_status           TEXT,
    updated_at            TEXT NOT NULL DEFAULT (datetime('now'))
);

-- One row per promotion, date-bounded. A tenant can have several (past/current/future);
-- NULL starts_at/ends_at means "always on", matching today's single-string behavior.
CREATE TABLE IF NOT EXISTS promotions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id      TEXT NOT NULL REFERENCES tenants(unit_id),
    text_th      TEXT NOT NULL,
    text_en      TEXT NOT NULL,
    starts_at    TEXT,
    ends_at      TEXT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Replaces the hardcoded "activities" array in kiosk_language.json. unit_id is nullable
-- (most demo events aren't tied to one shop). starts_at/ends_at are real datetimes now,
-- not display strings, so "what's on today" can be a WHERE clause instead of a static list.
-- event_type separates the two things this table holds: a short 'activity' (a two-hour
-- weekend workshop) and a mall-wide 'festival' (Songkran, a ten-day Christmas market).
-- A visitor asking "what festivals are on?" means something different from "what's on
-- today?", and without this column both questions have to return the same list.
CREATE TABLE IF NOT EXISTS events (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id          TEXT REFERENCES tenants(unit_id),
    event_type       TEXT NOT NULL DEFAULT 'activity',
    name_th          TEXT NOT NULL,
    name_en          TEXT NOT NULL,
    where_th         TEXT NOT NULL,
    where_en         TEXT NOT NULL,
    description_th   TEXT,
    description_en   TEXT,
    starts_at        TEXT NOT NULL,
    ends_at          TEXT NOT NULL,
    recurrence_rule  TEXT,
    image            TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

-- What each shop sells. Kept out of the tenants row (rather than another JSON blob column)
-- because products are the thing a visitor searches BY -- "where can I buy football boots"
-- has to reach the shop through its stock, which needs real rows to query and, later, to
-- embed individually.
CREATE TABLE IF NOT EXISTS products (
    product_id    TEXT PRIMARY KEY,
    unit_id       TEXT NOT NULL REFERENCES tenants(unit_id) ON DELETE CASCADE,
    name_th       TEXT NOT NULL,
    name_en       TEXT NOT NULL,
    -- 0 means "quoted on request" (an eye test, a gold valuation), not "free".
    price_thb     REAL NOT NULL DEFAULT 0,
    currency      TEXT NOT NULL DEFAULT 'THB',
    search_terms_json TEXT NOT NULL DEFAULT '[]',
    featured      INTEGER NOT NULL DEFAULT 0,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Replaces the hardcoded VENUE_INFO dict (mall hours/parking/wifi/contact FAQ).
CREATE TABLE IF NOT EXISTS venue_info (
    topic        TEXT PRIMARY KEY,
    answer_th    TEXT NOT NULL,
    answer_en    TEXT NOT NULL,
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- The actual LLM speed mechanism. cache_key already encodes intent + entity + language
-- + data_version, so a stale entry is simply unreachable once data_version moves on —
-- no separate invalidation pass needed, just an occasional sweep to keep the table small.
CREATE TABLE IF NOT EXISTS answer_cache (
    cache_key    TEXT PRIMARY KEY,
    answer_text  TEXT NOT NULL,
    data_version TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Replaces the in-memory-only SessionStore. updated_at is epoch seconds (REAL), not a
-- datetime string, so the existing TTL arithmetic (now - updated_at > ttl_s) ports over
-- unchanged instead of needing string-datetime comparisons.
CREATE TABLE IF NOT EXISTS sessions (
    session_id          TEXT PRIMARY KEY,
    turns_json          TEXT NOT NULL DEFAULT '[]',
    last_place_ids_json  TEXT NOT NULL DEFAULT '[]',
    updated_at           REAL NOT NULL
);

-- Replaces analytics/ask_log.jsonl. Records are stored as-is (payload_json) so
-- summarize_analytics() needs zero changes; ts is indexed so /api/analytics/summary
-- stops re-parsing the entire history on every call as the log grows.
CREATE TABLE IF NOT EXISTS analytics_events (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ts            TEXT NOT NULL,
    session_id    TEXT,
    payload_json  TEXT NOT NULL
);
"""

TENANT_JSON_FIELDS = ("services", "tags", "aliases_th", "aliases_en", "search_keywords", "images")

# PostgreSQL variant of the same schema. Only the dialect-specific pieces differ:
# AUTOINCREMENT -> GENERATED ... AS IDENTITY, datetime('now') -> now(), REAL -> DOUBLE
# PRECISION, INTEGER-as-boolean -> BOOLEAN. Everything else is byte-identical on purpose so
# the two stay easy to diff. The queries themselves are shared — see _PostgresBackend.
POSTGRES_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tenants (
    unit_id              TEXT PRIMARY KEY,
    display_name         TEXT NOT NULL,
    name_th              TEXT,
    name_en              TEXT,
    pronunciation_th      TEXT,
    category             TEXT,
    subcategory_th        TEXT,
    subcategory_en        TEXT,
    floor                TEXT,
    opening_hours         TEXT,
    description_th        TEXT,
    description_en        TEXT,
    services_json         TEXT NOT NULL DEFAULT '[]',
    tags_json             TEXT NOT NULL DEFAULT '[]',
    aliases_th_json        TEXT NOT NULL DEFAULT '[]',
    aliases_en_json        TEXT NOT NULL DEFAULT '[]',
    search_keywords_json   TEXT NOT NULL DEFAULT '[]',
    images_json           TEXT NOT NULL DEFAULT '[]',
    image_note           TEXT,
    route_enabled         BOOLEAN NOT NULL DEFAULT TRUE,
    -- See the SQLite schema above: participation is a property of the shop, not the dish.
    thai_chuay_thai       BOOLEAN NOT NULL DEFAULT FALSE,
    mock_status           TEXT,
    updated_at            TEXT NOT NULL DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
);

CREATE TABLE IF NOT EXISTS promotions (
    id           BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    unit_id      TEXT NOT NULL REFERENCES tenants(unit_id),
    text_th      TEXT NOT NULL,
    text_en      TEXT NOT NULL,
    starts_at    TEXT,
    ends_at      TEXT,
    created_at   TEXT NOT NULL DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS'),
    updated_at   TEXT NOT NULL DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
);

CREATE TABLE IF NOT EXISTS events (
    id               BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    unit_id          TEXT REFERENCES tenants(unit_id),
    event_type       TEXT NOT NULL DEFAULT 'activity',
    name_th          TEXT NOT NULL,
    name_en          TEXT NOT NULL,
    where_th         TEXT NOT NULL,
    where_en         TEXT NOT NULL,
    description_th   TEXT,
    description_en   TEXT,
    starts_at        TEXT NOT NULL,
    ends_at          TEXT NOT NULL,
    recurrence_rule  TEXT,
    image            TEXT,
    created_at       TEXT NOT NULL DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS'),
    updated_at       TEXT NOT NULL DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
);

CREATE TABLE IF NOT EXISTS products (
    product_id    TEXT PRIMARY KEY,
    unit_id       TEXT NOT NULL REFERENCES tenants(unit_id) ON DELETE CASCADE,
    name_th       TEXT NOT NULL,
    name_en       TEXT NOT NULL,
    price_thb     DOUBLE PRECISION NOT NULL DEFAULT 0,
    currency      TEXT NOT NULL DEFAULT 'THB',
    search_terms_json TEXT NOT NULL DEFAULT '[]',
    featured      BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at    TEXT NOT NULL DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
);

CREATE TABLE IF NOT EXISTS venue_info (
    topic        TEXT PRIMARY KEY,
    answer_th    TEXT NOT NULL,
    answer_en    TEXT NOT NULL,
    updated_at   TEXT NOT NULL DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
);

CREATE TABLE IF NOT EXISTS answer_cache (
    cache_key    TEXT PRIMARY KEY,
    answer_text  TEXT NOT NULL,
    data_version TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id          TEXT PRIMARY KEY,
    turns_json          TEXT NOT NULL DEFAULT '[]',
    last_place_ids_json  TEXT NOT NULL DEFAULT '[]',
    updated_at           DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics_events (
    id            BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    ts            TEXT NOT NULL,
    session_id    TEXT,
    payload_json  TEXT NOT NULL
);
"""

# pgvector only. The .npy + numpy cosine path stays the fallback when running on SQLite, so
# semantic search behaves identically either way — see ContentDB.search_similar_tenants().
PGVECTOR_SCHEMA_SQL = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS tenant_embeddings (
    unit_id    TEXT PRIMARY KEY REFERENCES tenants(unit_id) ON DELETE CASCADE,
    embedding  vector({EMBEDDING_DIM}) NOT NULL,
    updated_at TEXT NOT NULL DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
);
"""


class _SqliteBackend:
    """Wraps sqlite3 so ContentDB can talk to either engine through one shape."""

    name = "sqlite"
    supports_vector = False

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(SCHEMA_SQL)
        _add_missing_columns(self)
        self._conn.executescript(INDEX_SQL)
        _add_missing_columns(self)
        self._conn.commit()

    def execute(self, sql: str, params: tuple = ()):
        return self._conn.execute(sql, params)

    def executemany(self, sql: str, seq) -> None:
        self._conn.executemany(sql, seq)

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


# Indexes are created after ADDED_COLUMNS rather than with the tables. An index on a column
# that only exists after a migration cannot be created before that migration runs, and
# putting it in the schema DDL made an older database impossible to open at all: the
# failure came first and the fix never got a chance. Identical for both engines, since
# nothing here is dialect-specific.
INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_analytics_ts ON analytics_events(ts);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_events_window ON events(starts_at, ends_at);
CREATE INDEX IF NOT EXISTS idx_products_unit ON products(unit_id);
CREATE INDEX IF NOT EXISTS idx_promotions_unit ON promotions(unit_id);
CREATE INDEX IF NOT EXISTS idx_promotions_window ON promotions(starts_at, ends_at);
CREATE INDEX IF NOT EXISTS idx_tenants_category ON tenants(category);
"""


# Columns added to a table after it first shipped. `CREATE TABLE IF NOT EXISTS` will not add a
# column to a table that already exists, so without this a schema change means deleting the
# database — which throws away analytics history that no regeneration script can rebuild.
# `ALTER TABLE ... ADD COLUMN` with a default is supported by both SQLite and PostgreSQL.
ADDED_COLUMNS = [
    ("tenants", "thai_chuay_thai", "INTEGER NOT NULL DEFAULT 0", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("events", "event_type", "TEXT NOT NULL DEFAULT 'activity'", "TEXT NOT NULL DEFAULT 'activity'"),
    ("events", "description_th", "TEXT", "TEXT"),
    ("events", "description_en", "TEXT", "TEXT"),
]


def _add_missing_columns(backend) -> None:
    for table, column, sqlite_type, postgres_type in ADDED_COLUMNS:
        column_type = postgres_type if backend.name == "postgresql" else sqlite_type
        try:
            backend.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")
        except Exception:
            # Already present. Both engines raise on a duplicate column; PostgreSQL also
            # poisons the transaction, so the rollback has to happen before anything else runs.
            if backend.name == "postgresql":
                backend._conn.rollback()


class _PostgresBackend:
    """PostgreSQL + pgvector, presenting the same surface as _SqliteBackend.

    The queries in ContentDB are written once, in SQLite's `?` style; this translates them to
    `%s` on the way through. That keeps a single copy of the business SQL rather than two
    dialects drifting apart — the only genuinely divergent piece is the schema DDL above.
    """

    name = "postgresql"
    supports_vector = True

    def __init__(self, dsn: str) -> None:
        import psycopg
        from psycopg.rows import dict_row

        try:
            self._conn = psycopg.connect(dsn, autocommit=False, row_factory=dict_row)
        except psycopg.OperationalError as exc:
            raise RuntimeError(
                f"cannot reach PostgreSQL at {dsn.rsplit('@', 1)[-1]} — {exc}\n"
                "  start it:            docker compose up -d postgres\n"
                "  seed it once:        MUKUJO_KIOSK_DATABASE_URL=" + dsn + " python -X utf8 scripts/migrate_from_json.py\n"
                "  or use SQLite:       set MUKUJO_KIOSK_DATABASE_URL to an empty string"
            ) from exc
        with self._conn.cursor() as cur:
            cur.execute(POSTGRES_SCHEMA_SQL)
            try:
                cur.execute(PGVECTOR_SCHEMA_SQL)
            except Exception:
                # No pgvector extension available (e.g. stock postgres image): content tables
                # still work, semantic search falls back to the .npy path.
                self._conn.rollback()
                self.supports_vector = False
        self._conn.commit()
        _add_missing_columns(self)
        self._conn.commit()
        with self._conn.cursor() as cur:
            cur.execute(INDEX_SQL)
        self._conn.commit()

    @staticmethod
    def _translate(sql: str) -> str:
        return sql.replace("?", "%s")

    def execute(self, sql: str, params: tuple = ()):
        cur = self._conn.cursor()
        try:
            cur.execute(self._translate(sql), params)
        except Exception:
            # PostgreSQL aborts the whole transaction on any error and rejects every
            # subsequent statement with InFailedSqlTransaction until someone rolls back.
            # SQLite has no such state, so without this a single bad query would turn one
            # broken answer into a kiosk that fails every request until it is restarted.
            # Rolling back here keeps the failure local; the original error still raises.
            self._conn.rollback()
            raise
        return cur

    def executemany(self, sql: str, seq) -> None:
        try:
            with self._conn.cursor() as cur:
                cur.executemany(self._translate(sql), list(seq))
        except Exception:
            self._conn.rollback()
            raise

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


class ContentDB:
    """One shared connection + lock. See module docstring for the threading rationale."""

    def __init__(self, db_path: Path | str | None = None, *, database_url: str | None = None) -> None:
        """Backend selection, most explicit wins:

        `database_url=` -> PostgreSQL. `db_path=` -> that SQLite file. Neither -> whatever
        MUKUJO_KIOSK_DATABASE_URL / MUKUJO_KIOSK_DB_PATH configure. An explicit db_path must
        beat the env var: callers that pass one (tests, one-off tools) are asking for an
        isolated file, and quietly handing them the shared server instead would let a test
        that expects an empty database read — or write — production content.
        """
        self._lock = threading.Lock()
        if database_url:
            dsn = database_url
        elif db_path:
            dsn = ""
        else:
            dsn = DATABASE_URL
        if dsn:
            self.path = None
            self._conn = _PostgresBackend(dsn)
        else:
            self.path = Path(db_path) if db_path else DB_PATH
            self._conn = _SqliteBackend(self.path)

    @property
    def backend_name(self) -> str:
        return self._conn.name

    @property
    def supports_vector(self) -> bool:
        return self._conn.supports_vector

    # ---- tenants / promotions / events / venue_info (Phase B) ----

    def _row_to_tenant(self, row: sqlite3.Row, *, promo_th: str | None, promo_en: str | None) -> dict[str, Any]:
        tenant = {
            "unit_id": row["unit_id"],
            "display_name": row["display_name"],
            "name_th": row["name_th"],
            "name_en": row["name_en"],
            "pronunciation_th": row["pronunciation_th"],
            "category": row["category"],
            "subcategory_th": row["subcategory_th"],
            "subcategory_en": row["subcategory_en"],
            "floor": row["floor"],
            "opening_hours": row["opening_hours"],
            "description_th": row["description_th"],
            "description_en": row["description_en"],
            "image_note": row["image_note"],
            "route_enabled": bool(row["route_enabled"]),
            "thai_chuay_thai": bool(row["thai_chuay_thai"]),
            "mock_status": row["mock_status"],
            "promotion_th": promo_th,
            "promotion_en": promo_en,
        }
        for field in TENANT_JSON_FIELDS:
            tenant[field] = json.loads(row[f"{field}_json"] or "[]")
        return tenant

    def get_all_tenants_snapshot(self) -> list[dict[str, Any]]:
        """Startup snapshot used to build the in-memory place graph (names, hours,
        description, search aliases) — same shape as the old mock_venue_directory.json
        tenants array. Promotion text here reflects "active right now, at startup time";
        the two intents that actually answer promotion questions (_answer_promotion /
        _answer_promotions_overview) re-query fresh instead of trusting this snapshot,
        since staying accurate as promotions start/end is the entire point of this phase.
        """
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            rows = self._conn.execute("SELECT * FROM tenants").fetchall()
            promos = self._conn.execute(
                """SELECT unit_id, text_th, text_en FROM promotions
                   WHERE (starts_at IS NULL OR starts_at <= ?) AND (ends_at IS NULL OR ends_at >= ?)
                   ORDER BY id""",
                (now, now),
            ).fetchall()
            # One query for every shop's catalogue, grouped in Python. Per-tenant queries
            # here would be 100 round-trips on every startup for data that is always wanted
            # in full.
            product_rows = self._conn.execute(
                """SELECT product_id, unit_id, name_th, name_en, price_thb, currency, featured
                   FROM products ORDER BY unit_id, featured DESC, price_thb ASC, product_id ASC"""
            ).fetchall()
        active_by_unit: dict[str, dict[str, Any]] = {}
        for promo in promos:
            active_by_unit.setdefault(promo["unit_id"], dict(promo))
        products_by_unit: dict[str, list[dict[str, Any]]] = {}
        for row in product_rows:
            products_by_unit.setdefault(row["unit_id"], []).append(self._row_to_product(row))
        tenants = []
        for row in rows:
            tenant = self._row_to_tenant(
                row,
                promo_th=active_by_unit.get(row["unit_id"], {}).get("text_th"),
                promo_en=active_by_unit.get(row["unit_id"], {}).get("text_en"),
            )
            tenant["products"] = products_by_unit.get(row["unit_id"], [])
            tenants.append(tenant)
        return tenants

    def get_active_promotions(self, *, limit: int | None = None, now: str | None = None) -> list[dict[str, Any]]:
        """Shops with a promotion active right now, alphabetical by display name — same
        ordering _answer_promotions_overview used against the static JSON, so existing
        "which 3 shops" expectations don't shuffle just because the source moved."""
        now = now or datetime.now().isoformat(timespec="seconds")
        # One row per shop even when a shop has several promotions running at once.
        # `GROUP BY t.unit_id` would express that in SQLite, which silently picks an
        # arbitrary row for the ungrouped text columns — PostgreSQL rejects the same query
        # outright ("column p.text_th must appear in the GROUP BY clause"). ROW_NUMBER works
        # on both and, by ordering on p.id DESC, quotes the *newest* promotion — the same one
        # get_promotion_for_unit() quotes, so the overview and the per-shop answer can no
        # longer disagree about which promo a shop is running.
        sql = """SELECT unit_id, display_name, name_th, name_en, text_th, text_en FROM (
                    SELECT t.unit_id, t.display_name, t.name_th, t.name_en, p.text_th, p.text_en,
                           ROW_NUMBER() OVER (PARTITION BY t.unit_id ORDER BY p.id DESC) AS rn
                      FROM promotions p JOIN tenants t ON t.unit_id = p.unit_id
                     WHERE (p.starts_at IS NULL OR p.starts_at <= ?) AND (p.ends_at IS NULL OR p.ends_at >= ?)
                 ) ranked WHERE rn = 1 ORDER BY display_name"""
        if limit:
            sql += f" LIMIT {int(limit)}"
        with self._lock:
            rows = self._conn.execute(sql, (now, now)).fetchall()
        return [dict(row) for row in rows]

    def get_promotion_for_unit(self, unit_id: str, *, now: str | None = None) -> dict[str, Any] | None:
        """The promotion to quote for one specific shop: prefer one active right now;
        fall back to the most recently defined one so "does this shop ever run promos"
        still answers something sensible instead of a hard "no" the moment one expires."""
        now = now or datetime.now().isoformat(timespec="seconds")
        with self._lock:
            row = self._conn.execute(
                """SELECT text_th, text_en, starts_at, ends_at FROM promotions WHERE unit_id = ?
                   AND (starts_at IS NULL OR starts_at <= ?) AND (ends_at IS NULL OR ends_at >= ?)
                   ORDER BY id DESC LIMIT 1""",
                (unit_id, now, now),
            ).fetchone()
            if row is None:
                row = self._conn.execute(
                    "SELECT text_th, text_en, starts_at, ends_at FROM promotions WHERE unit_id = ? ORDER BY id DESC LIMIT 1",
                    (unit_id,),
                ).fetchone()
        return dict(row) if row else None

    def get_active_events(
        self,
        *,
        limit: int = 4,
        now: str | None = None,
        event_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """Events that haven't ended yet, soonest first — a Tuesday visitor no longer sees
        last weekend's workshop just because it's still first in a static list.

        `event_type` filters to 'activity' or 'festival'; None returns both, which is what
        the general "what's on?" question wants.
        """
        now = now or datetime.now().isoformat(timespec="seconds")
        sql = "SELECT * FROM events WHERE ends_at >= ?"
        params: list[Any] = [now]
        if event_type:
            sql += " AND event_type = ?"
            params.append(event_type)
        sql += " ORDER BY starts_at LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    def get_current_festival(self, *, now: str | None = None) -> dict[str, Any] | None:
        """The festival running right now, if any — started already and not yet over.

        Distinct from get_active_events(event_type='festival'), which also returns festivals
        that are still weeks away. The kiosk uses this for "is anything on today?", where a
        December market announced in August would be a wrong answer, not an early one.
        """
        now = now or datetime.now().isoformat(timespec="seconds")
        with self._lock:
            row = self._conn.execute(
                """SELECT * FROM events WHERE event_type = 'festival'
                   AND starts_at <= ? AND ends_at >= ? ORDER BY starts_at LIMIT 1""",
                (now, now),
            ).fetchone()
        return dict(row) if row else None

    # ---- products ----

    def get_products_for_unit(self, unit_id: str, *, limit: int = 12) -> list[dict[str, Any]]:
        """One shop's catalogue, featured item first then cheapest — the featured item is
        what its promotion talks about, so it should lead the answer."""
        with self._lock:
            rows = self._conn.execute(
                """SELECT product_id, unit_id, name_th, name_en, price_thb, currency, featured
                   FROM products WHERE unit_id = ?
                   ORDER BY featured DESC, price_thb ASC, product_id ASC LIMIT ?""",
                (unit_id, limit),
            ).fetchall()
        return [self._row_to_product(row) for row in rows]

    def all_products(self) -> list[dict[str, Any]]:
        """Every product with the shop that sells it, for the API to rank.

        Ranking lives in the API, not here, because matching a visitor's words needs Thai
        word segmentation and the fuzzy scoring that already powers shop search — a SQL
        LIKE cannot connect "watches" to "Wristwatch" or "ผ้าอ้อมเด็ก" to "ผ้าอ้อมสำเร็จรูป".
        At ~400 rows this is one cheap query, not a scan worth optimising.
        """
        with self._lock:
            rows = self._conn.execute(
                """SELECT p.product_id, p.unit_id, p.name_th, p.name_en, p.price_thb, p.currency,
                          p.featured, p.search_terms_json, t.display_name, t.floor
                     FROM products p JOIN tenants t ON t.unit_id = p.unit_id
                    ORDER BY p.featured DESC, p.price_thb ASC, p.product_id ASC"""
            ).fetchall()
        results = []
        for row in rows:
            product = self._row_to_product(row)
            product["display_name"] = row["display_name"]
            product["floor"] = row["floor"]
            try:
                product["search_terms"] = json.loads(row["search_terms_json"])
            except (TypeError, ValueError):
                product["search_terms"] = []
            results.append(product)
        return results

    @staticmethod
    def _row_to_product(row: Any) -> dict[str, Any]:
        return {
            "product_id": row["product_id"],
            "unit_id": row["unit_id"],
            "name_th": row["name_th"],
            "name_en": row["name_en"],
            "price_thb": float(row["price_thb"]),
            "currency": row["currency"],
            "featured": bool(row["featured"]),
        }

    def product_count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"])

    def get_venue_info(self, topic: str) -> dict[str, str] | None:
        with self._lock:
            row = self._conn.execute("SELECT answer_th, answer_en FROM venue_info WHERE topic = ?", (topic,)).fetchone()
        return dict(row) if row else None

    def data_version(self) -> str:
        """Cheap fingerprint of "has any content changed" — no write path needs to
        remember to bump a counter, any UPDATE naturally moves its table's MAX(updated_at)."""
        with self._lock:
            # Aliased so the row reads the same whether it's an sqlite3.Row or a psycopg dict.
            stamps = [
                str(self._conn.execute(f"SELECT COALESCE(MAX(updated_at), '') AS stamp FROM {table}").fetchone()["stamp"])
                for table in ("tenants", "promotions", "events", "venue_info", "products")
            ]
        return hashlib.md5("|".join(stamps).encode("utf-8")).hexdigest()[:12]

    # ---- semantic search (pgvector) ----

    def upsert_tenant_embedding(self, unit_id: str, vector: list[float]) -> None:
        """Store one tenant's bge-m3 vector. No-op without pgvector so the SQLite path
        silently keeps using the .npy index instead of erroring."""
        if not self.supports_vector:
            return
        literal = "[" + ",".join(f"{value:.8f}" for value in vector) + "]"
        with self._lock:
            self._conn.execute(
                """INSERT INTO tenant_embeddings (unit_id, embedding) VALUES (?, ?::vector)
                   ON CONFLICT(unit_id) DO UPDATE SET embedding = excluded.embedding""",
                (unit_id, literal),
            )
            self._conn.commit()

    def search_similar_tenants(self, vector: list[float], *, limit: int = 8) -> list[tuple[str, float]]:
        """Nearest tenants by cosine similarity, as (unit_id, similarity) sorted best-first.

        pgvector's `<=>` is cosine *distance*, so similarity is 1 - distance — matching the
        cosine scores the numpy path produces, which is what MIN_ASK_SCORE was calibrated
        against. Returns [] without pgvector so callers fall back to the .npy index.
        """
        if not self.supports_vector or not vector:
            return []
        literal = "[" + ",".join(f"{value:.8f}" for value in vector) + "]"
        with self._lock:
            rows = self._conn.execute(
                """SELECT unit_id, 1 - (embedding <=> ?::vector) AS similarity
                   FROM tenant_embeddings ORDER BY embedding <=> ?::vector LIMIT ?""",
                (literal, literal, limit),
            ).fetchall()
        return [(row["unit_id"], float(row["similarity"])) for row in rows]

    def embedding_count(self) -> int:
        if not self.supports_vector:
            return 0
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) AS n FROM tenant_embeddings").fetchone()["n"])

    # ---- answer cache (Phase C) ----

    def cache_get(self, cache_key: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT answer_text FROM answer_cache WHERE cache_key = ?", (cache_key,)).fetchone()
        return row["answer_text"] if row else None

    def cache_put(self, cache_key: str, answer_text: str, data_version: str) -> None:
        with self._lock:
            # Portable upsert: SQLite has supported ON CONFLICT DO UPDATE since 3.24, so this
            # replaces the SQLite-only "INSERT OR REPLACE" without needing two variants.
            self._conn.execute(
                """INSERT INTO answer_cache (cache_key, answer_text, data_version) VALUES (?, ?, ?)
                   ON CONFLICT(cache_key) DO UPDATE SET answer_text = excluded.answer_text,
                       data_version = excluded.data_version""",
                (cache_key, answer_text, data_version),
            )
            # Sweep entries from older data_versions so the table doesn't grow forever
            # across repeated content edits during a long-running kiosk process.
            self._conn.execute("DELETE FROM answer_cache WHERE data_version != ?", (data_version,))
            self._conn.commit()

    # ---- sessions (Phase D) — same interface SessionStore already exposed ----

    def get(self, session_id: str | None) -> dict[str, Any]:
        empty = {"turns": [], "last_place_ids": []}
        if not session_id:
            return empty
        now = time.time()
        with self._lock:
            self._prune_sessions(now)
            row = self._conn.execute(
                "SELECT turns_json, last_place_ids_json FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
        if not row:
            return empty
        return {"turns": json.loads(row["turns_json"]), "last_place_ids": json.loads(row["last_place_ids_json"])}

    def update(self, session_id: str | None, *, user_text: str, answer_text: str, place_ids: list[str]) -> None:
        if not session_id:
            return
        now = time.time()
        with self._lock:
            self._prune_sessions(now)
            row = self._conn.execute(
                "SELECT turns_json, last_place_ids_json FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            turns = json.loads(row["turns_json"]) if row else []
            last_place_ids = json.loads(row["last_place_ids_json"]) if row else []
            turns.extend([{"role": "user", "content": user_text}, {"role": "assistant", "content": answer_text}])
            turns = turns[-(MAX_HISTORY_TURNS * 2):]
            if place_ids:
                last_place_ids = place_ids[:8]
            self._conn.execute(
                """INSERT INTO sessions (session_id, turns_json, last_place_ids_json, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(session_id) DO UPDATE SET turns_json = excluded.turns_json,
                       last_place_ids_json = excluded.last_place_ids_json, updated_at = excluded.updated_at""",
                (session_id, json.dumps(turns), json.dumps(last_place_ids), now),
            )
            self._conn.commit()

    def _prune_sessions(self, now: float) -> None:
        self._conn.execute("DELETE FROM sessions WHERE ? - updated_at > ?", (now, SESSION_TTL_S))

    # ---- analytics (Phase D) ----

    def log_ask_turn(self, record: dict[str, Any]) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO analytics_events (ts, session_id, payload_json) VALUES (?, ?, ?)",
                (record.get("ts") or datetime.now().isoformat(timespec="seconds"), record.get("session_id"), json.dumps(record, ensure_ascii=False)),
            )
            self._conn.commit()

    def read_analytics(self, *, days: int | None = None) -> list[dict[str, Any]]:
        sql = "SELECT payload_json FROM analytics_events"
        params: tuple[Any, ...] = ()
        if days:
            cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
            sql += " WHERE ts >= ?"
            params = (cutoff,)
        sql += " ORDER BY ts"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [json.loads(row["payload_json"]) for row in rows]

    def analytics_count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) AS n FROM analytics_events").fetchone()["n"])

    def clear_analytics(self) -> None:
        """Used by scripts/seed_analytics.py --fresh; never called from the running app."""
        with self._lock:
            self._conn.execute("DELETE FROM analytics_events")
            self._conn.commit()

    def clear_operational(self) -> None:
        """Drop live conversation state: sessions + the answer cache.

        The SQLite path gets this for free (tests and demos point at a fresh file), but a
        PostgreSQL server outlives the process, so anything that assumes "no visitor has
        ever asked anything" has to say so explicitly. Content tables are left alone —
        use import_schema_reset() for those.
        """
        with self._lock:
            self._conn.execute("DELETE FROM sessions")
            self._conn.execute("DELETE FROM answer_cache")
            self._conn.commit()

    def import_analytics_records(self, records: list[dict[str, Any]]) -> int:
        """One-time backfill of the pre-migration JSONL log — see migrate_from_json.py.
        Not used on the live logging path (log_ask_turn is); this exists so switching
        storage doesn't silently erase analytics history that already existed."""
        if not records:
            return 0
        with self._lock:
            self._conn.executemany(
                "INSERT INTO analytics_events (ts, session_id, payload_json) VALUES (?, ?, ?)",
                [
                    (record.get("ts") or "", record.get("session_id"), json.dumps(record, ensure_ascii=False))
                    for record in records
                ],
            )
            self._conn.commit()
        return len(records)

    # ---- import helpers (used by migrate_from_json.py) ----

    def import_schema_reset(self) -> None:
        """Wipe content tables for a clean re-import — used only by the migration
        script, never at runtime. Sessions/cache/analytics are untouched: re-running a
        content import mid-demo shouldn't drop live conversations or logged history."""
        with self._lock:
            for table in ("products", "promotions", "events", "venue_info", "tenants"):
                self._conn.execute(f"DELETE FROM {table}")
            self._conn.commit()

    def import_tenant(self, tenant: dict[str, Any]) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO tenants (unit_id, display_name, name_th, name_en, pronunciation_th, category,
                       subcategory_th, subcategory_en, floor, opening_hours, description_th, description_en,
                       services_json, tags_json, aliases_th_json, aliases_en_json, search_keywords_json,
                       images_json, image_note, route_enabled, thai_chuay_thai, mock_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    tenant["unit_id"],
                    tenant.get("display_name") or tenant.get("name_th") or tenant.get("name_en") or tenant["unit_id"],
                    tenant.get("name_th"),
                    tenant.get("name_en"),
                    tenant.get("pronunciation_th"),
                    tenant.get("category"),
                    tenant.get("subcategory_th"),
                    tenant.get("subcategory_en"),
                    tenant.get("floor"),
                    tenant.get("opening_hours"),
                    tenant.get("description_th"),
                    tenant.get("description_en"),
                    json.dumps(tenant.get("services") or []),
                    json.dumps(tenant.get("tags") or []),
                    json.dumps(tenant.get("aliases_th") or []),
                    json.dumps(tenant.get("aliases_en") or []),
                    json.dumps(tenant.get("search_keywords") or []),
                    json.dumps(tenant.get("images") or []),
                    tenant.get("image_note"),
                    # SQLite stores this as INTEGER, PostgreSQL as BOOLEAN; a Python bool
                    # binds correctly to both, and bool(row[...]) reads back the same either way.
                    bool(tenant.get("route_enabled", True)),
                    bool(tenant.get("thai_chuay_thai", False)),
                    tenant.get("mock_status"),
                ),
            )
            self._conn.commit()

    def import_promotion(self, unit_id: str, text_th: str, text_en: str, *, starts_at: str | None = None, ends_at: str | None = None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO promotions (unit_id, text_th, text_en, starts_at, ends_at) VALUES (?, ?, ?, ?, ?)",
                (unit_id, text_th, text_en, starts_at, ends_at),
            )
            self._conn.commit()

    def import_event(
        self,
        *,
        name_th: str,
        name_en: str,
        where_th: str,
        where_en: str,
        starts_at: str,
        ends_at: str,
        unit_id: str | None = None,
        recurrence_rule: str | None = None,
        image: str | None = None,
        event_type: str = "activity",
        description_th: str | None = None,
        description_en: str | None = None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO events (unit_id, event_type, name_th, name_en, where_th, where_en,
                       description_th, description_en, starts_at, ends_at, recurrence_rule, image)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    unit_id,
                    event_type,
                    name_th,
                    name_en,
                    where_th,
                    where_en,
                    description_th,
                    description_en,
                    starts_at,
                    ends_at,
                    recurrence_rule,
                    image,
                ),
            )
            self._conn.commit()

    def import_product(self, unit_id: str, product: dict[str, Any]) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO products (product_id, unit_id, name_th, name_en, price_thb,
                       currency, search_terms_json, featured)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(product_id) DO UPDATE SET
                       name_th = excluded.name_th, name_en = excluded.name_en,
                       price_thb = excluded.price_thb, currency = excluded.currency,
                       search_terms_json = excluded.search_terms_json, featured = excluded.featured""",
                (
                    product["product_id"],
                    unit_id,
                    product.get("name_th") or "",
                    product.get("name_en") or "",
                    float(product.get("price_thb") or 0),
                    product.get("currency") or "THB",
                    json.dumps(product.get("search_terms") or [], ensure_ascii=False),
                    bool(product.get("featured")),
                ),
            )
            self._conn.commit()

    def import_venue_info(self, topic: str, answer_th: str, answer_en: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO venue_info (topic, answer_th, answer_en) VALUES (?, ?, ?)",
                (topic, answer_th, answer_en),
            )
            self._conn.commit()

    def counts(self) -> dict[str, int]:
        # Aliased, not indexed by position: psycopg rows are dicts, so fetchone()[0] raises
        # KeyError on the PostgreSQL backend. Every aggregate in this file names its column.
        with self._lock:
            return {
                table: int(self._conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"])
                for table in ("tenants", "promotions", "events", "venue_info", "products")
            }
