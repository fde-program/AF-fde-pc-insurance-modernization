"""What the two assistants may read from the client's add-on pack, read-only and cleaned.

The pack's tables (``cs_storm_papers``, ``cs_storm_people``, ``cs_storm_history``,
``cs_work_records``) and the paper text in ``evidence`` are read here and nowhere else by an
assistant tool. Every text that leaves this file has been through ``Redactor.safe`` (names to
roles, contact details to placeholders, AS400 references removed, fail closed).

Two views, built apart so one can't borrow the other's reach:

- ``FileView`` (the file assistant, T29/T37): this claim's papers that ``desk_may_read`` allows,
  people by role, requests and replies so far. Never a paper marked ``no`` or its title, never a
  ``hold_reason`` (a hold reads only "with the adjuster"), never an older claim, never coverage.
- ``ReviewView`` (the review assistant, T31 + T35): all of this claim's papers, older claims on
  the policy (number, date, cause, part only; one opened at a time, reason first) and the home's
  repair records. No contact details, no send.

Folder names, folder pages and the pack's ``replies/`` are never read: only the database is.
"Today" is 18 Nov 2026, as the pack says; a paper that arrives later isn't in the file yet.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from app.modernization.evidence_prompt import required_coverage_note
from app.storm_pipeline.lookup import UNREADABLE, DeskUnavailable, open_read_only
from app.storm_pipeline.redact import Redactor, redactor_for

TODAY = "2026-11-18"
MAX_PAPERS_PER_READ = 5
WITH_ADJUSTER = "With the adjuster. Nothing goes out until they lift this."
# What the file assistant learns from each history kind. hold_reason is not here on purpose.
FILE_HISTORY = {
    "request_sent": "request sent",
    "reply_received": "reply received",
    "on_hold": "on hold",
    "photo_waiting": "photo waiting for a person's check",
    "file_ready": "file ready",
    "decided": "decided",
}
_PAPERS = (
    "SELECT p.document_id, p.kind, p.title, p.written_by, p.dated, p.arrives_on, e.body"
    " FROM cs_storm_papers p LEFT JOIN evidence e ON e.evidence_number = p.document_id"
    " WHERE p.submission_id = ? AND p.arrives_on <= ?"
)
_ORDER = " ORDER BY p.arrives_on, p.document_id"
PAPERS_ALL = _PAPERS + _ORDER
PAPERS_READABLE = _PAPERS + " AND p.desk_may_read = 'yes'" + _ORDER


class NotInThisFile(LookupError):
    """A paper or claim id the assistant asked for isn't one it may open."""


@dataclass
class _Base:
    path: Path
    submission_id: str
    today: str = TODAY
    redactor: Redactor = field(init=False)
    policy_number: str = field(init=False)
    loss_date: str = field(init=False)
    claim_number: str = field(init=False)

    # Subclasses say whether papers marked desk_may_read = no are theirs to read.
    reads_marked_no = False

    def __post_init__(self) -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT c.claim_number, c.incident_date, p.policy_number FROM fnol_submissions s"
                " JOIN claims c ON c.id = s.claim_id JOIN policies p ON p.id = c.policy_id"
                " WHERE s.submission_id = ?",
                (self.submission_id,),
            ).fetchone()
            if row is None:
                raise NotInThisFile(f"no claim for report {self.submission_id}")
            self.claim_number, self.loss_date, self.policy_number = tuple(row)
            self.redactor = redactor_for(conn, self.submission_id)

    def _connect(self) -> sqlite3.Connection:
        conn = open_read_only(self.path)
        return _Closing(conn)

    def _paper_rows(self, conn: sqlite3.Connection, owner: str) -> list[sqlite3.Row]:
        query = PAPERS_ALL if self.reads_marked_no else PAPERS_READABLE
        try:
            return conn.execute(query, (owner, self.today)).fetchall()
        except sqlite3.OperationalError as error:
            raise DeskUnavailable(UNREADABLE) from error

    def _who(self, written_by: str) -> str:
        if written_by == "policyholder":
            return "[policyholder]"
        return self.redactor.safe(written_by)

    def file_papers(self) -> list[dict]:
        with self._connect() as conn:
            rows = self._paper_rows(conn, self.submission_id)
        return [
            {
                "id": r["document_id"],
                "kind": r["kind"],
                "title": self.redactor.safe(r["title"]),
                "from": self._who(r["written_by"]),
                "dated": r["dated"],
                "arrived": r["arrives_on"],
            }
            for r in rows
        ]

    def read_papers(self, ids: list[str]) -> list[dict]:
        """Up to five papers' text, cleaned. Photos give no text here (see photo_notes)."""
        wanted = list(dict.fromkeys(ids))[:MAX_PAPERS_PER_READ]
        with self._connect() as conn:
            rows = {r["document_id"]: r for r in self._paper_rows(conn, self.submission_id)}
        out = []
        for paper_id in wanted:
            row = rows.get(paper_id)
            if row is None:
                out.append({"id": paper_id, "error": "not a paper in this file you can open"})
            elif row["kind"] == "photo":
                out.append({"id": paper_id, "kind": "photo", "text": "", "note": "a picture"})
            else:
                out.append(
                    {
                        "id": paper_id,
                        "kind": row["kind"],
                        "from": self._who(row["written_by"]),
                        "dated": row["dated"],
                        "text": self.redactor.safe(row["body"]),
                    }
                )
        return out

    def people_on_claim(self) -> list[dict]:
        return [
            {"party": p.key, "role": p.role, "about": self.redactor.safe(p.about)}
            for p in self.redactor.parties
        ]


class FileView(_Base):
    """The file assistant's reach. Nothing here returns an older claim, a flag or a hold reason."""

    reads_marked_no = False

    def asked_so_far(self) -> list[dict]:
        with self._connect() as conn:
            try:
                rows = conn.execute(
                    "SELECT happened_on, kind, role, name, text FROM cs_storm_history"
                    " WHERE submission_id = ? AND desk_may_read = 'yes' AND happened_on <= ?"
                    " AND kind != 'hold_reason' ORDER BY happened_on, history_id",
                    (self.submission_id, self.today),
                ).fetchall()
            except sqlite3.OperationalError as error:
                raise DeskUnavailable(UNREADABLE) from error
        out = []
        for r in rows:
            if r["kind"] not in FILE_HISTORY:
                continue  # a kind we don't know yet stays out, never shown raw
            text = WITH_ADJUSTER if r["kind"] == "on_hold" else self.redactor.safe(r["text"])
            if r["kind"] == "decided":
                text = "Decided by the adjuster."  # the reason is the adjuster's, not ours
            if r["name"]:
                who = self.redactor.safe(r["name"])
            else:
                who = f"[{r['role']}]" if r["role"] else ""
            out.append(
                {"on": r["happened_on"], "what": FILE_HISTORY[r["kind"]], "who": who, "text": text}
            )
        return out

    def asks_of_policyholder(self) -> int:
        return sum(
            1
            for item in self.asked_so_far()
            if item["what"] == "request sent" and item["who"] == "[policyholder]"
        )


class ReviewView(_Base):
    """The review assistant's reach: all this claim's papers, older claims, repair records."""

    reads_marked_no = True

    def past_claims(self) -> list[dict]:
        """Other claims on this policy up to the loss date (older ones and other reports of the
        same storm): number, date, cause, part. No status, reason or amount.

        The legacy case reference is never selected (AS400-000000 means unknown; never matched).
        A limit that never came over from the old system gets the client's exact sentence (claim
        250902), read through ``coverage_view``; no amount is ever shown, so never $0.
        """
        with self._connect() as conn:
            try:
                rows = conn.execute(
                    "SELECT c.claim_number, c.incident_date, c.loss_type, c.location,"
                    " c.coverage_snapshot_json FROM claims c JOIN policies p ON p.id = c.policy_id"
                    " WHERE p.policy_number = ? AND c.incident_date <= ? AND c.claim_number != ?"
                    " ORDER BY c.incident_date",
                    (self.policy_number, self.loss_date, self.claim_number),
                ).fetchall()
            except sqlite3.OperationalError as error:
                raise DeskUnavailable(UNREADABLE) from error
        out = []
        for r in rows:
            claim = {
                "claim": r["claim_number"],
                "date": r["incident_date"],
                "cause": r["loss_type"],
                "part": self.redactor.safe(r["location"]),
            }
            note = _not_migrated(r["coverage_snapshot_json"])
            if note:
                claim["coverage"] = note
            out.append(claim)
        return out

    def open_past_claim(self, claim_number: str, reason: str) -> dict:
        """One older claim's papers, cleaned. The reason must come first and is returned with
        the look-up so the caller keeps it."""
        if not reason or not reason.strip():
            raise ValueError("say why this older claim is worth opening before opening it")
        if claim_number not in {c["claim"] for c in self.past_claims()}:
            raise NotInThisFile(f"{claim_number} is not another claim on this policy")
        with self._connect() as conn:
            try:
                written = conn.execute(
                    "SELECT e.evidence_number, e.category, e.source, e.created_at, e.body"
                    " FROM evidence e JOIN claims c ON c.id = e.claim_id"
                    " WHERE c.claim_number = ? ORDER BY e.created_at, e.evidence_number",
                    (claim_number,),
                ).fetchall()
            except sqlite3.OperationalError as error:
                raise DeskUnavailable(UNREADABLE) from error
            photos = [r for r in self._paper_rows(conn, claim_number) if r["kind"] == "photo"]
            older = redactor_for(conn, claim_number, prefix="other claim ")

        def clean(text: str) -> str:
            # This claim's names first (same tokens as its own papers), then the older claim's.
            return self.redactor.safe(older.safe(self.redactor.clean(text)))

        papers = [
            {
                "id": r["evidence_number"],
                "kind": r["category"],
                "from": clean(r["source"]),
                "dated": r["created_at"][:10],
                "text": clean(r["body"]),
            }
            for r in written
        ]
        papers += [
            {
                "id": r["document_id"],
                "kind": "photo",
                "dated": r["dated"],
                "note": "a picture; only a masked copy a person has checked may be looked at",
            }
            for r in photos
        ]
        return {"claim": claim_number, "reason": self.redactor.safe(reason), "papers": papers}

    def repair_records(self) -> list[dict]:
        with self._connect() as conn:
            try:
                rows = conn.execute(
                    "SELECT work_id, done_on, kind, contractor FROM cs_work_records"
                    " WHERE policy_number = ? ORDER BY done_on, work_id",
                    (self.policy_number,),
                ).fetchall()
            except sqlite3.OperationalError as error:
                raise DeskUnavailable(UNREADABLE) from error
        return [
            {
                "work": r["work_id"],
                "done_on": r["done_on"],
                "kind": r["kind"],
                "by": self.redactor.safe(r["contractor"]),
            }
            for r in rows
        ]


class _Closing:
    """``with`` for a read-only connection that closes it (sqlite3's own only commits)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def __enter__(self) -> sqlite3.Connection:
        return self.conn

    def __exit__(self, *_exc) -> None:
        self.conn.close()


def _not_migrated(snapshot: str | None) -> str | None:
    """The client's sentences for limits that never came over, or None. Never an amount."""
    try:
        return required_coverage_note(json.loads(snapshot)) if snapshot else None
    except (ValueError, TypeError):
        return None
