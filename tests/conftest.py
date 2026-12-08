"""Test-session setup: point the kiosk API at an isolated, freshly-seeded SQLite DB
instead of the real demo database (data_processed/mukujo_content.db), so repeated test
runs never see answer-cache or session state left over from a previous run, and tests
never write into real analytics/session data. Must set the env var before any test
module imports grand_quartier_kiosk_api, since that import builds a module-level
ContentDB singleton immediately — conftest.py is guaranteed to load first.

The same suite runs against PostgreSQL by exporting MUKUJO_KIOSK_DATABASE_URL, which is
how the Postgres port is verified — the assertions are about kiosk behaviour, so any
result that differs between the two backends is a porting bug by definition:

    docker compose up -d postgres
    MUKUJO_KIOSK_DATABASE_URL=postgresql://mukujo:mukujo@127.0.0.1:15432/mukujo pytest tests/

Use a throwaway database for that: unlike the SQLite path (a fresh temp file per run),
this drops and recreates the content tables in whatever database the URL points at.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT / "scripts"))

_tmp_dir = Path(tempfile.mkdtemp(prefix="mukujo_test_db_"))
os.environ["MUKUJO_KIOSK_DB_PATH"] = str(_tmp_dir / "test_content.db")
# PostgreSQL is the product's default; the suite opts out unless the URL is given explicitly,
# so `pytest tests/` needs no container and stays under a minute. Passing the URL runs exactly
# the same assertions against PostgreSQL, which is how the port stays verified.
os.environ.setdefault("MUKUJO_KIOSK_DATABASE_URL", "")

from content_db import ContentDB  # noqa: E402
from migrate_from_json import (  # noqa: E402
    LANGUAGE_CONFIG,
    MOCK_DIRECTORY,
    migrate_events,
    migrate_festivals,
    migrate_tenants,
    migrate_venue_info,
)

_directory = json.loads(MOCK_DIRECTORY.read_text(encoding="utf-8"))
_language_config = json.loads(LANGUAGE_CONFIG.read_text(encoding="utf-8"))
_db = ContentDB()
if _db.backend_name != "sqlite":
    # A temp file gives the SQLite path a clean slate for free; a shared server does not.
    # clear_operational() matters as much as the content reset: sessions surviving from a
    # previous run mean no turn is ever "context-free", which silently disables the answer
    # cache the cache tests are asserting on.
    _db.import_schema_reset()
    _db.clear_operational()
    _db.clear_analytics()
migrate_tenants(_db, _directory.get("tenants", []))
migrate_events(_db, _language_config.get("activities", []))
migrate_festivals(_db)
migrate_venue_info(_db, _language_config.get("venue_info", {}))
# Analytics/sessions/answer_cache stay empty — each test that cares about them seeds or
# monkeypatches its own state (see tests/test_kiosk_analytics.py).
