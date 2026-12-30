"""T26: submission id -> the desk's claim number, read-only."""

from __future__ import annotations

import sqlite3

import pytest

from app.storm_pipeline.lookup import (
    NOT_LOADED,
    UNREADABLE,
    DeskUnavailable,
    claim_for_submission,
)
from tests.storm_support import copy_db


def test_rb7801_maps_to_its_claim_number_with_one_read(tmp_path, desk_db, monkeypatch):
    db = copy_db(desk_db, tmp_path)
    with sqlite3.connect(db) as conn:
        expected = conn.execute(
            "SELECT c.claim_number FROM fnol_submissions s JOIN claims c ON c.id = s.claim_id"
            " WHERE s.submission_id = 'RB-7801'"
        ).fetchone()[0]
        before = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    seen: list[str] = []
    real_connect = sqlite3.connect

    def traced(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        conn.set_trace_callback(seen.append)
        return conn

    monkeypatch.setattr(sqlite3, "connect", traced)
    found = claim_for_submission(db, "RB-7801")
    monkeypatch.undo()
    assert found.status == "found" and found.claim_number == expected
    assert expected.startswith("JVM-CL-")
    statements = [s for s in seen if s.strip().upper().startswith(("SELECT", "INSERT", "UPDATE"))]
    assert len(statements) == 1
    assert statements[0].startswith("SELECT") and "FROM fnol_submissions" in statements[0]
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == before


def test_an_id_never_loaded_is_not_loaded_not_a_guess(tmp_path, desk_db):
    found = claim_for_submission(copy_db(desk_db, tmp_path), "RB-9999")
    assert found.status == NOT_LOADED and found.claim_number is None


def test_a_missing_database_gives_the_plain_message_and_creates_nothing(tmp_path):
    missing = tmp_path / "nope.db"
    with pytest.raises(DeskUnavailable, match="can't be read right now"):
        claim_for_submission(missing, "RB-7801")
    assert not missing.exists()


def test_a_locked_database_gives_the_plain_message(tmp_path, desk_db):
    db = copy_db(desk_db, tmp_path)
    holder = sqlite3.connect(db)
    holder.execute("PRAGMA locking_mode = EXCLUSIVE")
    holder.execute("BEGIN EXCLUSIVE")
    try:
        with pytest.raises(DeskUnavailable) as caught:
            claim_for_submission(db, "RB-7801")
        assert str(caught.value) == UNREADABLE
    finally:
        holder.rollback()
        holder.close()
