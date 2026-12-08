#!/usr/bin/env python3
"""One-time ETL: mock_venue_directory.json + kiosk_language.json (activities/venue_info)
-> mukujo_content.db. See DATABASE_MIGRATION_PLAN.md Phase A.

Re-runnable: wipes and rebuilds the content tables only (sessions/answer_cache/analytics
are untouched, so re-importing content mid-demo doesn't drop live conversations or logs).

Event dates are illustrative demo data computed relative to "today" (whenever this script
runs), since the source only ever had display strings like "เสาร์-อาทิตย์นี้ 14:00-16:00"
rather than real dates — there was nothing more precise to migrate from.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from content_db import ContentDB  # noqa: E402
from mock_catalog import FESTIVALS  # noqa: E402

MOCK_DIRECTORY = ROOT / "data_processed" / "mock_venue_directory.json"
LANGUAGE_CONFIG = ROOT / "config" / "kiosk_language.json"
ANALYTICS_LOG = Path(os.environ.get("MUKUJO_KIOSK_ANALYTICS_LOG", str(ROOT / "analytics" / "ask_log.jsonl")))
EMBEDDINGS_MATRIX = ROOT / "data_processed" / "tenant_embeddings.npy"
EMBEDDINGS_IDS = ROOT / "data_processed" / "tenant_embeddings_ids.json"


def next_weekday(base: datetime, target_weekday: int) -> datetime:
    """target_weekday: Monday=0 ... Sunday=6. Next occurrence at/after base (today counts
    if it already matches)."""
    delta = (target_weekday - base.weekday()) % 7
    return base + timedelta(days=delta)


def migrate_tenants(db: ContentDB, tenants: list[dict]) -> tuple[int, int]:
    tenant_count = 0
    promo_count = 0
    for tenant in tenants:
        if not tenant.get("unit_id"):
            continue
        db.import_tenant(tenant)
        for product in tenant.get("products") or []:
            db.import_product(tenant["unit_id"], product)
        tenant_count += 1
        promo_th = tenant.get("promotion_th")
        promo_en = tenant.get("promotion_en")
        if promo_th or promo_en:
            # Always-on (NULL/NULL window) — matches today's single-string behavior exactly,
            # no regression from this import. Give a promotion a real window later by editing
            # its starts_at/ends_at directly (that's the whole point of this migration).
            db.import_promotion(tenant["unit_id"], promo_th or promo_en, promo_en or promo_th)
            promo_count += 1
    return tenant_count, promo_count


def migrate_events(db: ContentDB, activities: list[dict]) -> int:
    now = datetime.now().replace(microsecond=0)
    count = 0
    for activity in activities:
        when_th = activity.get("when_th", "")
        # The source data never had real dates, only display strings — map each of the 3
        # demo activities onto a concrete near-future window so "what's on today/this
        # weekend" means something real. End is always derived from start (never computed
        # independently) so the window can't invert depending on which weekday this runs.
        # Recurrence stays a free-text hint (DATABASE_MIGRATION_PLAN.md explicitly defers
        # real RRULE parsing to a later phase).
        if "เสาร์-อาทิตย์" in when_th:
            start = next_weekday(now, 5).replace(hour=14, minute=0, second=0)  # Saturday
            end = (start + timedelta(days=1)).replace(hour=16, minute=0, second=0)  # Sunday
            recurrence = "weekly:sat,sun"
        elif "ศุกร์" in when_th:
            start = next_weekday(now, 4).replace(hour=18, minute=0, second=0)  # Friday
            end = start + timedelta(hours=2)
            recurrence = "weekly:fri"
        elif "ทุกวัน" in when_th:
            start = now.replace(hour=11, minute=0, second=0)
            end = (now + timedelta(days=30)).replace(hour=20, minute=0, second=0)
            recurrence = "daily"
        else:
            start = now
            end = now + timedelta(days=7)
            recurrence = None
        db.import_event(
            name_th=activity.get("name_th") or "",
            name_en=activity.get("name_en") or "",
            where_th=activity.get("where_th") or "",
            where_en=activity.get("where_en") or "",
            starts_at=start.isoformat(timespec="seconds"),
            ends_at=end.isoformat(timespec="seconds"),
            recurrence_rule=recurrence,
        )
        count += 1
    return count


def migrate_analytics_log(db: ContentDB) -> int:
    """One-time backfill of the pre-migration JSONL log, so switching storage doesn't
    silently erase analytics history that already exists. Skipped (not re-imported) if
    analytics_events already has rows — this part of the script is not meant to be
    re-run, unlike the content tables above, since ask_log.jsonl keeps growing on its own
    until the app is actually cut over to logging into the DB."""
    if db.analytics_count() > 0:
        print(f"  analytics:  skipped (already has {db.analytics_count()} rows)")
        return 0
    if not ANALYTICS_LOG.exists():
        print("  analytics:  skipped (no ask_log.jsonl found)")
        return 0
    records = []
    with ANALYTICS_LOG.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return db.import_analytics_records(records)


def migrate_festivals(db: ContentDB, *, today: datetime | None = None) -> int:
    """Mall-wide seasonal festivals, anchored to the year this runs in.

    The catalogue stores (month, day) pairs rather than full dates on purpose: fixed years
    would leave the demo showing nothing but expired festivals a year later. Each window is
    placed in the current year, and one that has already finished rolls to next year — so
    there is always something upcoming, and "what festivals are on?" is never empty.

    A window whose end month is earlier than its start month crosses New Year (the Christmas
    market runs 1 Dec - 5 Jan), so its end date belongs to the following year.
    """
    now = today or datetime.now()
    count = 0
    for festival in FESTIVALS:
        start_month, start_day, end_month, end_day = festival["window"]
        year = now.year
        start = datetime(year, start_month, start_day, 10, 0, 0)
        end_year = year + 1 if end_month < start_month else year
        end = datetime(end_year, end_month, end_day, 22, 0, 0)
        if end < now:  # already over this year — show next year's edition instead
            start = start.replace(year=year + 1)
            end = end.replace(year=end_year + 1)
        db.import_event(
            event_type="festival",
            name_th=festival["name_th"],
            name_en=festival["name_en"],
            where_th=festival["where_th"],
            where_en=festival["where_en"],
            description_th=festival["description_th"],
            description_en=festival["description_en"],
            starts_at=start.isoformat(timespec="seconds"),
            ends_at=end.isoformat(timespec="seconds"),
            recurrence_rule="yearly",
        )
        count += 1
    return count


def migrate_embeddings(db: ContentDB) -> int:
    """Load the offline bge-m3 index (scripts/build_embeddings.py) into pgvector.

    Must run *after* migrate_tenants: tenant_embeddings.unit_id is a FK ON DELETE CASCADE,
    so import_schema_reset() wipes the vectors along with the tenants they point at.

    No-ops on SQLite (no pgvector) and when the .npy index hasn't been built — semantic
    search then keeps using whichever index it can find, exactly as before. Embeddings are
    copied, never recomputed here, so this needs no Ollama and no GPU.
    """
    if not db.supports_vector:
        return 0
    if not EMBEDDINGS_MATRIX.exists() or not EMBEDDINGS_IDS.exists():
        return 0
    try:
        import numpy as np
    except ImportError:
        return 0
    matrix = np.load(EMBEDDINGS_MATRIX)
    ids = json.loads(EMBEDDINGS_IDS.read_text(encoding="utf-8"))
    if matrix.shape[0] != len(ids):
        print(f"  embeddings: skipped (index mismatch: {matrix.shape[0]} vectors, {len(ids)} ids)")
        return 0
    known = {tenant["unit_id"] for tenant in db.get_all_tenants_snapshot()}
    count = 0
    for index, unit_id in enumerate(ids):
        if unit_id not in known:
            continue  # tenant dropped from the directory since the index was built
        db.upsert_tenant_embedding(unit_id, [float(value) for value in matrix[index]])
        count += 1
    return count


def migrate_venue_info(db: ContentDB, venue_info: dict) -> int:
    th = venue_info.get("th", {})
    en = venue_info.get("en", {})
    count = 0
    for topic in set(th) | set(en):
        db.import_venue_info(topic, th.get(topic) or en.get(topic) or "", en.get(topic) or th.get(topic) or "")
        count += 1
    return count


def seed_if_empty(db: ContentDB) -> bool:
    """Called from GrandQuartierKioskTools on startup: a fresh clone has no
    mukujo_content.db (it's gitignored — see DATABASE_MIGRATION_PLAN.md), so seed it from
    the still-tracked JSON automatically instead of leaving the kiosk to boot with zero
    tenants. No-ops instantly once the DB is populated (every subsequent boot). Does not
    backfill analytics — that's historical data from a specific machine's real traffic,
    not something a fresh install should try to fabricate."""
    if db.counts()["tenants"] > 0:
        return False
    directory = json.loads(MOCK_DIRECTORY.read_text(encoding="utf-8"))
    language_config = json.loads(LANGUAGE_CONFIG.read_text(encoding="utf-8"))
    migrate_tenants(db, directory.get("tenants", []))
    migrate_events(db, language_config.get("activities", []))
    migrate_festivals(db)
    migrate_venue_info(db, language_config.get("venue_info", {}))
    migrate_embeddings(db)
    return True


def main() -> None:
    directory = json.loads(MOCK_DIRECTORY.read_text(encoding="utf-8"))
    language_config = json.loads(LANGUAGE_CONFIG.read_text(encoding="utf-8"))

    db = ContentDB()
    db.import_schema_reset()

    tenant_count, promo_count = migrate_tenants(db, directory.get("tenants", []))
    event_count = migrate_events(db, language_config.get("activities", []))
    festival_count = migrate_festivals(db)
    venue_info_count = migrate_venue_info(db, language_config.get("venue_info", {}))
    embedding_count = migrate_embeddings(db)

    print(f"Imported into {db.path or db.backend_name}")
    print(f"  tenants:    {tenant_count}")
    print(f"  promotions: {promo_count}")
    print(f"  activities: {event_count}")
    print(f"  festivals:  {festival_count}")
    print(f"  products:   {db.product_count()}")
    print(f"  venue_info: {venue_info_count}")
    if db.supports_vector:
        print(f"  embeddings: {embedding_count} vectors in pgvector")
    analytics_count = migrate_analytics_log(db)
    if analytics_count:
        print(f"  analytics:  {analytics_count} backfilled rows")
    print(f"  counts():   {db.counts()}")


if __name__ == "__main__":
    main()
