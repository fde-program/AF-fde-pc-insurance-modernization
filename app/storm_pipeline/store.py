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
import time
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
    at         TEXT NOT NULL,
    charged    INTEGER,
    runner_reported INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS second_looks (
    claim       TEXT NOT NULL,
    photo_id    TEXT NOT NULL,
    reason      TEXT NOT NULL,
    first_json  TEXT NOT NULL,
    second_json TEXT NOT NULL,
    at          TEXT NOT NULL,
    PRIMARY KEY (claim, photo_id)
);
CREATE TABLE IF NOT EXISTS model_switch (
    id      INTEGER PRIMARY KEY,
    action  TEXT NOT NULL,
    actor   TEXT NOT NULL,
    at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS send_switch (
    id      INTEGER PRIMARY KEY,
    action  TEXT NOT NULL,
    actor   TEXT NOT NULL,
    at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS request_decisions (
    thread   TEXT NOT NULL,
    claim    TEXT NOT NULL,
    item_key TEXT NOT NULL,
    item     TEXT NOT NULL,
    decision TEXT NOT NULL,
    send_key TEXT,
    at       TEXT NOT NULL,
    PRIMARY KEY (thread, claim, item_key)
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

# One runner process at a time: this guards the in-flight budget across the job's threads.
_LOCK = threading.Condition()
_IN_FLIGHT: dict[str, int] = {}
PROBE_WAIT_SECONDS = 120.0  # how long a look waits for the claim's first call to be measured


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
            columns = {r["name"] for r in conn.execute("PRAGMA table_info(model_calls)")}
            if "charged" not in columns:  # stores made before the charged column
                conn.execute("ALTER TABLE model_calls ADD COLUMN charged INTEGER")
            if "runner_reported" not in columns:
                conn.execute(
                    "ALTER TABLE model_calls ADD COLUMN runner_reported INTEGER NOT NULL DEFAULT 0"
                )
            old = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'request_plans'"
            ).fetchone()
            if old:  # a store from before plans were keyed by claim: carry its rows over
                conn.execute(  # INSERT OR IGNORE, so running it again changes nothing
                    "INSERT OR IGNORE INTO request_decisions"
                    " (thread, claim, item_key, item, decision, send_key, at)"
                    " SELECT thread, claim, item_key, item, decision, send_key, at"
                    " FROM request_plans"
                )  # the old table stays: append-only history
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
        if row is None:
            return None
        # Saved before results were keyed by photo id: the stored id may be the hash.
        return {**json.loads(row["result_json"]), "masked_sha256": masked_sha256}

    def save_look(self, part: str, result: dict) -> None:
        with self.connect() as c:
            c.execute(
                "INSERT OR REPLACE INTO photo_looks (masked_sha256, reported_part, result_json)"
                " VALUES (?, ?, ?)",
                (result["masked_sha256"], part, json.dumps(result, sort_keys=True)),
            )

    # -- model calls and the per-claim budget

    @staticmethod
    def _insert_call(c, row: dict) -> None:
        c.execute(
            "INSERT INTO model_calls (claim, job_id, event_kind, step, photo_id, model,"
            " tokens_in, tokens_out, outcome, at, charged)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
                row.get("charged"),
            ),
        )

    def record_call(self, **row) -> None:
        """One model call. `charged` is what counts against the budget: the real tokens, or
        the reserved estimate when the reply had no token count (never 0 for a billed call)."""
        with self.connect() as c:
            self._insert_call(c, row)

    def record_look(self, part: str, result: dict | None, **row) -> None:
        """The call row and the photo's look in one transaction, before anything else happens.

        A crash after this commits finds the look in the cache on resume: no second call and no
        second charge. A crash before it loses the reply, so that call is made again.
        """
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                self._insert_call(c, row)
                if result is not None:
                    c.execute(
                        "INSERT OR REPLACE INTO photo_looks"
                        " (masked_sha256, reported_part, result_json) VALUES (?, ?, ?)",
                        (result["masked_sha256"], part, json.dumps(result, sort_keys=True)),
                    )
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise

    def unreported(self, claim: str, photo_id: str) -> list[dict]:
        """Calls on this photo not yet told to the runner's meter (a crash came in between)."""
        with self.connect() as c:
            rows = c.execute(
                "SELECT * FROM model_calls WHERE claim = ? AND photo_id = ?"
                " AND runner_reported = 0 ORDER BY id",
                (claim, photo_id),
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_reported(self, call_id: int) -> None:
        with self.connect() as c:
            c.execute("UPDATE model_calls SET runner_reported = 1 WHERE id = ?", (call_id,))

    def calls(self, claim: str | None = None) -> list[dict]:
        with self.connect() as c:
            rows = c.execute(
                "SELECT * FROM model_calls WHERE ? IS NULL OR claim = ? ORDER BY id",
                (claim, claim),
            ).fetchall()
        return [dict(r) for r in rows]

    def claim_tokens(self, claim: str) -> tuple[int, int]:
        """(tokens charged to this claim so far, the largest single call)."""
        charged = "COALESCE(charged, COALESCE(tokens_in,0) + COALESCE(tokens_out,0))"
        with self.connect() as c:
            row = c.execute(
                f"SELECT COALESCE(SUM({charged}), 0) AS used,"  # noqa: S608 (fixed text)
                f" COALESCE(MAX({charged}), 0) AS biggest FROM model_calls WHERE claim = ?",
                (claim,),
            ).fetchone()
        return int(row["used"]), int(row["biggest"])

    def reserve(self, claim: str, budget: int, estimate: int) -> int | None:
        """Before a call: reserve its expected tokens, or None if it would go over budget.

        Expected = the larger of the estimate and the biggest call this claim has made. Until a
        claim has one measured call, only one of its calls is in flight (the others wait), so
        a claim whose calls run large is stopped before the second one, even with 4 looks in
        parallel. The reservation stays until release(), which comes after the call is
        recorded, so a parallel look always sees either the reservation or the recorded call.
        """
        with _LOCK:
            deadline = time.monotonic() + PROBE_WAIT_SECONDS
            while True:
                used, biggest = self.claim_tokens(claim)
                in_flight = _IN_FLIGHT.get(claim, 0)
                left = deadline - time.monotonic()
                if biggest or not in_flight or left <= 0:
                    break
                _LOCK.wait(timeout=min(1.0, left))
            expected = max(estimate, biggest)
            if used + in_flight + expected > budget:
                return None
            _IN_FLIGHT[claim] = in_flight + expected
            return expected

    def release(self, claim: str, reserved: int) -> None:
        with _LOCK:
            left = _IN_FLIGHT.get(claim, 0) - reserved
            if left > 0:
                _IN_FLIGHT[claim] = left
            else:
                _IN_FLIGHT.pop(claim, None)
            _LOCK.notify_all()

    @staticmethod
    def in_flight(claim: str) -> int:
        with _LOCK:
            return _IN_FLIGHT.get(claim, 0)

    # -- T30: the review assistant's one stronger look, both answers and the reason

    def saved_second_look(self, claim: str, photo_id: str) -> dict | None:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM second_looks WHERE claim = ? AND photo_id = ?", (claim, photo_id)
            ).fetchone()
        if row is None:
            return None
        return {
            "reason": row["reason"],
            "first": json.loads(row["first_json"]),
            "second": json.loads(row["second_json"]),
            "at": row["at"],
        }

    def second_look_photos(self, claim: str) -> list[str]:
        with self.connect() as c:
            rows = c.execute("SELECT photo_id FROM second_looks WHERE claim = ?", (claim,))
            return [r["photo_id"] for r in rows.fetchall()]

    def save_second_look(
        self, claim: str, photo_id: str, reason: str, first: dict, second: dict
    ) -> None:
        with self.connect() as c:
            c.execute(
                "INSERT OR IGNORE INTO second_looks"
                " (claim, photo_id, reason, first_json, second_json, at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    claim,
                    photo_id,
                    reason,
                    json.dumps(first, sort_keys=True),
                    json.dumps(second, sort_keys=True),
                    now(),
                ),
            )

    # -- the storm lead's model switch (its own log, apart from holds)

    def switch_log(self) -> list[dict]:
        with self.connect() as c:
            rows = c.execute("SELECT * FROM model_switch ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def log_audit_pending(self, claim: str, action: str, actor: str) -> None:
        """The desk's outcome audit row couldn't be written; the requested row is there."""
        with self.connect() as c:
            c.execute(
                "INSERT INTO hold_log (claim, action, actor, reason, at)"
                " VALUES (?, 'audit_pending', ?, ?, ?)",
                (claim, actor, action, now()),
            )

    def log_switch(self, action: str, actor: str) -> None:
        with self.connect() as c:
            c.execute(
                "INSERT INTO model_switch (action, actor, at) VALUES (?, ?, ?)",
                (action, actor, now()),
            )

    # -- T37: the storm lead's send switch, and each job's decision per requested item

    def sending_switched_off(self) -> bool:
        with self.connect() as c:
            row = c.execute("SELECT action FROM send_switch ORDER BY id DESC LIMIT 1").fetchone()
        return bool(row and row["action"] == "sending_off")

    def log_send_switch(self, action: str, actor: str) -> None:
        with self.connect() as c:
            c.execute(
                "INSERT INTO send_switch (action, actor, at) VALUES (?, ?, ?)",
                (action, actor, now()),
            )

    def plan(self, thread: str, claim: str, item_key: str) -> dict | None:
        """Keyed by claim too: a thread reused for another claim never gets this one's plan."""
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM request_decisions WHERE thread = ? AND claim = ? AND item_key = ?",
                (thread, claim, item_key),
            ).fetchone()
        return dict(row) if row else None

    def save_plan(
        self,
        thread: str,
        claim: str,
        item_key: str,
        item: str,
        decision: str,
        send_key: str | None,
        at: str,
    ) -> dict:
        """The decision for this job and item, kept so a resumed job repeats it exactly."""
        with self.connect() as c:
            c.execute(
                "INSERT OR IGNORE INTO request_decisions"
                " (thread, claim, item_key, item, decision, send_key, at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (thread, claim, item_key, item, decision, send_key, at),
            )
        return self.plan(thread, claim, item_key)

    def hold_unsent_plan(self, thread: str, claim: str, item_key: str, rule: str, at: str) -> dict:
        """A planned send that never started, now stopped by a gate: keep it held for good, so a
        later resume can't revive it. Only a 'send' plan changes; any other decision stands."""
        with self.connect() as c:
            c.execute(
                "UPDATE request_decisions SET decision = ?, send_key = NULL, at = ?"
                " WHERE thread = ? AND claim = ? AND item_key = ? AND decision = 'send'",
                (f"held:{rule}", at, thread, claim, item_key),
            )
        return self.plan(thread, claim, item_key)

    def planned_sends(self, claim: str) -> list[dict]:
        """Every request this pipeline decided to send for a claim, oldest first."""
        with self.connect() as c:
            rows = c.execute(
                "SELECT * FROM request_decisions WHERE claim = ? AND decision = 'send' ORDER BY at",
                (claim,),
            ).fetchall()
        return [dict(r) for r in rows]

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
