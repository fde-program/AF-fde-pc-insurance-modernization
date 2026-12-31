"""A desk database with the client's add-on pack v1.2 loaded, built once per test module."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.seed import seed_database
from scripts import claims_set, storm_addon


@pytest.fixture(scope="module")
def addon_db(tmp_path_factory):
    folder = tmp_path_factory.mktemp("addon")
    settings = Settings(database_path=folder / "desk.db", outbox_ledger_path=folder / "ledger.log")
    seed_database(settings.database_path)
    claims_set.load(settings, claims_set.DEFAULT_SET)
    storm_addon.load(settings)
    return settings.database_path
