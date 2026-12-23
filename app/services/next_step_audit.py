"""Record that an adjuster turned down a suggested next-step note (ticket T22).

Dana's auditors want to see that a suggestion was made and that a person chose not to use it.
One audit entry is written: who (from the sign-in), when, the claim and the codes of the
missing items the draft named. The draft text is never stored, and the claim, its evidence and
its status are never changed. The missing items are worked out here on the server, from the
claim as it is now, never taken from the browser.

T23: the adjuster picks one reason (one click) and may add a short note. The reason code goes in
the same audit entry. The note is optional, at most 200 characters, and is kept in its own table,
shown only on the claim's own page. It is never logged, never put in an error message, and never
read by the next-step rules, the AI summary or any prompt.
"""

from __future__ import annotations

from app.db import connect, transaction
from app.domain import Role
from app.modernization.missing_item import find_missing
from app.modernization.next_request import REFUSED, _allowed
from app.repositories import Repositories
from app.services.common import record_audit, utc_now

ACTION = "next_step.draft_discarded"
NOTE_MAX = 200
REASONS: dict[str, str] = {
    "already_sent": "The customer already sent it",
    "wrong_item": "It asks for the wrong item",
    "not_needed_yet": "Not needed yet",
    "other": "Other",
}


class Refused(Exception):
    """Not allowed, or no such claim: the same words either way, so nothing is revealed."""

    def __init__(self) -> None:
        super().__init__(REFUSED)


def record_draft_discarded(
    repos: Repositories, actor_id: str, claim_number: str, reason: str, note: str = ""
) -> dict:
    # Only adjusters see the Next step panel, so only an adjuster can turn a draft down.
    actor = repos.get_actor(actor_id)
    if not _allowed(repos, actor_id) or actor is None or actor.role is not Role.ADJUSTER:
        raise Refused()
    # T23: a known reason is required; the note is optional and short. Same refusal either way.
    note = note.strip()
    if reason not in REASONS or len(note) > NOTE_MAX:
        raise Refused()
    claim = repos.get_claim(claim_number)
    if claim is None:
        raise Refused()
    check = find_missing(
        {
            "claim_number": claim["claim_number"],
            "status": claim["status"],
            "coverage_snapshot_json": claim["coverage_snapshot"],
        },
        claim["evidence"],
    )
    # The page only offers a draft when something is missing. A decided claim, or one with nothing
    # missing, has no draft to turn down, so a direct request for one is refused the same way.
    if check.decided or not check.items:
        raise Refused()
    details = {"missing_items": [item.code for item in check.items], "reason": reason}
    now = utc_now()
    with transaction(repos.database_path) as connection:
        record_audit(
            connection,
            actor_id=actor_id,
            action=ACTION,
            entity_type="claim",
            entity_id=claim["claim_number"],
            details=details,
            created_at=now,
        )
        if note:
            connection.execute(
                "INSERT INTO discard_notes(claim_number, actor_id, reason, note, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (claim["claim_number"], actor_id, reason, note, now),
            )
    return details


def reason_counts(repos: Repositories) -> list[tuple[str, int]]:
    """Turn-downs per reason, for the System evidence page. Never reads the notes."""
    counts = dict.fromkeys(REASONS, 0)
    with connect(repos.database_path) as connection:
        rows = connection.execute(
            """
            SELECT json_extract(details_json, '$.reason') AS reason, COUNT(*) AS n
            FROM audit_log WHERE action = ? GROUP BY reason
            """,
            (ACTION,),
        ).fetchall()
    for row in rows:
        if row["reason"] in counts:
            counts[row["reason"]] = row["n"]
    return [(REASONS[code], n) for code, n in counts.items()]


def discard_notes(repos: Repositories, claim_number: str) -> list[dict]:
    """The notes for one claim, for that claim's own page only."""
    with connect(repos.database_path) as connection:
        rows = connection.execute(
            """
            SELECT n.reason, n.note, n.created_at, a.name AS actor_name
            FROM discard_notes n JOIN actors a ON a.id = n.actor_id
            WHERE n.claim_number = ? ORDER BY n.created_at DESC, n.id DESC
            """,
            (claim_number,),
        ).fetchall()
    return [{**dict(row), "reason": REASONS.get(row["reason"], "Other")} for row in rows]
