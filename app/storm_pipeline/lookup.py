"""Submission id (RB-7801) -> the desk's claim number, read-only (T26).

Storm files are matched on submission id because claim numbers differ from fork to fork. The
database is opened read-only (`mode=ro`), so the lookup can never create or change a claim.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

DECIDED = frozenset({"APPROVED", "DENIED"})
NOT_LOADED = "not loaded"
UNREADABLE = "The desk's database can't be read right now; the runner tries this job again later."


class DeskUnavailable(RuntimeError):
    """The database is locked or missing. Raised so the runner retries the job later."""


@dataclass(frozen=True)
class Found:
    status: str  # "found" or NOT_LOADED
    claim_number: str | None = None
    claim_status: str | None = None
    policy_number: str | None = None

    @property
    def decided(self) -> bool:
        return self.claim_status in DECIDED


def open_read_only(path: Path) -> sqlite3.Connection:
    if not Path(path).exists():
        raise DeskUnavailable(UNREADABLE)
    try:
        conn = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True, timeout=1)
    except sqlite3.OperationalError as error:
        raise DeskUnavailable(UNREADABLE) from error
    conn.row_factory = sqlite3.Row
    return conn


def claim_for_submission(path: Path, submission_id: str) -> Found:
    """One read: fnol_submissions, joined to claims by id for the number and its state."""
    conn = open_read_only(path)
    try:
        row = conn.execute(
            "SELECT c.claim_number, c.status, p.policy_number FROM fnol_submissions s"
            " JOIN claims c ON c.id = s.claim_id JOIN policies p ON p.id = c.policy_id"
            " WHERE s.submission_id = ?",
            (submission_id,),
        ).fetchone()
    except sqlite3.OperationalError as error:
        raise DeskUnavailable(UNREADABLE) from error
    finally:
        conn.close()
    if row is None:
        return Found(NOT_LOADED)
    return Found("found", row["claim_number"], row["status"], row["policy_number"])


def desk_history(path: Path, policy_number: str, before: str) -> tuple[list[dict], str | None]:
    """The desk's own claims on a policy dated before `before`, and the policy's start date.

    Only number, date, cause, location and whether it is still open are read: never the
    summary, the decision or its reason, an amount or a legacy reference (AS400-000000 means
    "unknown" and is never matched). Coverage is not read here at all.
    """
    conn = open_read_only(path)
    try:
        rows = conn.execute(
            "SELECT c.claim_number, c.incident_date, c.loss_type, c.location, c.status"
            " FROM claims c JOIN policies p ON p.id = c.policy_id"
            " WHERE p.policy_number = ? AND c.incident_date < ? ORDER BY c.incident_date",
            (policy_number, before),
        ).fetchall()
        started = conn.execute(
            "SELECT effective_date FROM policies WHERE policy_number = ?", (policy_number,)
        ).fetchone()
    except sqlite3.OperationalError as error:
        raise DeskUnavailable(UNREADABLE) from error
    finally:
        conn.close()
    return [dict(r) for r in rows], (started["effective_date"] if started else None)
