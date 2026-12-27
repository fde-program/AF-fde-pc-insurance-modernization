"""Our own small store, .local/storm/pipeline.sqlite (git-ignored).

The runner gives each job its own thread, so anything a claim needs across jobs lives here:
photo looks by masked SHA-256, every model call (for the cost report), holds and their log,
draft requests, the evidence each claim has had, and the evidence version each job used.
The hold log and the call log are append-only.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS photo_looks (
    masked_sha256 TEXT NOT NULL,
    reported_part TEXT NOT NULL,
    result_json   TEXT NOT NULL,
    PRIMARY KEY (masked_sha256, reported_part)
);
CREATE TABLE IF NOT EXISTS model_calls (
    id         INTEGER PRIMARY KEY,
    claim      TEXT NOT NULL,
    job_id     INTEGER,
    event_kind TEXT,
    step       TEXT NOT NULL,
    photo_id   TEXT NOT NULL,
    model      TEXT,
    tokens_in  INTEGER,
    tokens_out INTEGER,
    outcome    TEXT NOT NULL,
    at         TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS holds (
    claim   TEXT PRIMARY KEY,
    set_by  TEXT NOT NULL,
    reason  TEXT NOT NULL,
    set_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hold_log (
    id      INTEGER PRIMARY KEY,
    claim   TEXT NOT NULL,
    action  TEXT NOT NULL,
    actor   TEXT NOT NULL,
    reason  TEXT,
    at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts (
    claim            TEXT NOT NULL,
    item_key         TEXT NOT NULL,
    item             TEXT NOT NULL,
    text             TEXT NOT NULL,
    status           TEXT NOT NULL,
    updated_at       TEXT NOT NULL,
    PRIMARY KEY (claim, item_key)
);
CREATE TABLE IF NOT EXISTS claim_evidence (
    claim   TEXT NOT NULL,
    kind    TEXT NOT NULL,
    item_id TEXT NOT NULL,
    PRIMARY KEY (claim, kind, item_id)
);
CREATE TABLE IF NOT EXISTS claim_as_of (
    claim TEXT PRIMARY KEY,
    as_of TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS job_versions (
    job_id           INTEGER PRIMARY KEY,
    claim            TEXT NOT NULL,
    evidence_version TEXT NOT NULL,
    at               TEXT NOT NULL
);
"""

_LOCK = threading.Lock()  # one runner process at a time; this guards the in-flight budget
_IN_FLIGHT: dict[str, int] = {}


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.executescript(SCHEMA)
            yield conn
        finally:
            conn.close()

    # -- photo looks (cache)

    def cached_look(self, masked_sha256: str, part: str) -> dict | None:
        with self.connect() as c:
            row = c.execute(
                "SELECT result_json FROM photo_looks WHERE masked_sha256 = ? AND reported_part = ?",
                (masked_sha256, part),
            ).fetchone()
        return json.loads(row["result_json"]) if row else None

    def save_look(self, part: str, result: dict) -> None:
        with self.connect() as c:
            c.execute(
                "INSERT OR REPLACE INTO photo_looks (masked_sha256, reported_part, result_json)"
                " VALUES (?, ?, ?)",
                (result["id"], part, json.dumps(result, sort_keys=True)),
            )

    # -- model calls and the per-claim budget

    def record_call(self, **row) -> None:
        with self.connect() as c:
            c.execute(
                "INSERT INTO model_calls (claim, job_id, event_kind, step, photo_id, model,"
                " tokens_in, tokens_out, outcome, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["claim"],
                    row.get("job_id"),
                    row.get("event_kind"),
                    row["step"],
                    row["photo_id"],
                    row.get("model"),
                    row.get("tokens_in"),
                    row.get("tokens_out"),
                    row["outcome"],
                    now(),
                ),
            )

    def calls(self, claim: str | None = None) -> list[dict]:
        with self.connect() as c:
            rows = c.execute(
                "SELECT * FROM model_calls WHERE ? IS NULL OR claim = ? ORDER BY id",
                (claim, claim),
            ).fetchall()
        return [dict(r) for r in rows]

    def claim_tokens(self, claim: str) -> tuple[int, int]:
        """(tokens used by every call on this claim so far, the largest single call)."""
        with self.connect() as c:
            row = c.execute(
                "SELECT COALESCE(SUM(COALESCE(tokens_in,0) + COALESCE(tokens_out,0)), 0) AS used,"
                " COALESCE(MAX(COALESCE(tokens_in,0) + COALESCE(tokens_out,0)), 0) AS biggest"
                " FROM model_calls WHERE claim = ?",
                (claim,),
            ).fetchone()
        return int(row["used"]), int(row["biggest"])

    def reserve(self, claim: str, budget: int, estimate: int) -> int | None:
        """Before a call: reserve its expected tokens, or None if it would go over budget.

        Expected = the larger of the estimate and the biggest call this claim has made, so a
        claim whose calls run large stops before the call that would cross the budget.
        """
        with _LOCK:
            used, biggest = self.claim_tokens(claim)
            expected = max(estimate, biggest)
            if used + _IN_FLIGHT.get(claim, 0) + expected > budget:
                return None
            _IN_FLIGHT[claim] = _IN_FLIGHT.get(claim, 0) + expected
            return expected

    def release(self, claim: str, reserved: int) -> None:
        with _LOCK:
            _IN_FLIGHT[claim] = max(0, _IN_FLIGHT.get(claim, 0) - reserved)

    # -- holds

    def active_hold(self, claim: str) -> dict | None:
        with self.connect() as c:
            row = c.execute("SELECT * FROM holds WHERE claim = ?", (claim,)).fetchone()
        return dict(row) if row else None

    def hold_log(self, claim: str) -> list[dict]:
        with self.connect() as c:
            rows = c.execute(
                "SELECT * FROM hold_log WHERE claim = ? ORDER BY id", (claim,)
            ).fetchall()
        return [dict(r) for r in rows]

    # -- drafts

    def drafts(self, claim: str) -> dict[str, dict]:
        with self.connect() as c:
            rows = c.execute("SELECT * FROM drafts WHERE claim = ?", (claim,)).fetchall()
        return {r["item_key"]: dict(r) for r in rows}

    def put_draft(self, claim: str, key: str, item: str, text: str, status: str) -> None:
        with self.connect() as c:
            c.execute(
                "INSERT INTO drafts (claim, item_key, item, text, status, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (claim, item_key) DO UPDATE SET"
                " item = excluded.item, text = excluded.text, status = excluded.status,"
                " updated_at = excluded.updated_at",
                (claim, key, item, text, status, now()),
            )

    # -- evidence a claim has had, and as-of dates

    def add_evidence(self, claim: str, kind: str, item_id: str) -> None:
        with self.connect() as c:
            c.execute(
                "INSERT OR IGNORE INTO claim_evidence (claim, kind, item_id) VALUES (?, ?, ?)",
                (claim, kind, item_id),
            )

    def evidence(self, claim: str, kind: str) -> set[str]:
        with self.connect() as c:
            rows = c.execute(
                "SELECT item_id FROM claim_evidence WHERE claim = ? AND kind = ?", (claim, kind)
            ).fetchall()
        return {r["item_id"] for r in rows}

    def as_of(self, claim: str, new: str | None) -> str | None:
        """The latest date this claim's events have reached (papers arrive up to it)."""
        with self.connect() as c:
            row = c.execute("SELECT as_of FROM claim_as_of WHERE claim = ?", (claim,)).fetchone()
            current = row["as_of"] if row else None
            if new and (current is None or new > current):
                c.execute(
                    "INSERT OR REPLACE INTO claim_as_of (claim, as_of) VALUES (?, ?)", (claim, new)
                )
                current = new
        return current

    def record_version(self, job_id: int | None, claim: str, version: str) -> None:
        if job_id is None:
            return
        with self.connect() as c:
            c.execute(
                "INSERT OR IGNORE INTO job_versions (job_id, claim, evidence_version, at)"
                " VALUES (?, ?, ?, ?)",
                (job_id, claim, version, now()),
            )
