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

import re
import unicodedata
from datetime import UTC, datetime, timedelta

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


DOUBLE_SUBMIT_SECONDS = 10
NO_REASON = "No reason (turned down before reasons were asked)"


# A phone number (7+ digits with spaces, dots, dashes or brackets) or an email in a note.
_DIGIT_WORD = r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)"
_DOT = r"(?:\.|\s*(?:\[dot\]|\(dot\))\s*|\sdot\s)"
_WORD_DOT = r"(?:\s*(?:\[dot\]|\(dot\))\s*|\sdot\s)"
_ENDINGS = "com|net|org|edu|gov|us|ca|uk|co|io|info|biz|me|de|in|au"
CONTACT_IN_NOTE = re.compile(
    # A phone shape: (313) 555-0199, 313.555.0199, +1 313 555 0199, 3135550199, 555-1234.
    # Not dates (2026-12-23, 12-23-2026), policy numbers (POL-2024-0001234) or amounts.
    r"(?<![\w-])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?![\w-])"
    r"|(?<![\w-])\d{3}[\s.-]\d{4}(?![\w-])"
    # An email, also written out: jo@example.com, jo@mail.example.ca, jo [at] example.com,
    # jo at example dot com. Any ending of two or more letters. A plain "." counts only with no
    # space around it, so "met at the house. Photos ok" is not taken for an email.
    rf"|[\w.+-]+\s*(?:@|\[at\]|\(at\))\s*[\w-]+(?:{_DOT}[\w-]+)*{_DOT}[a-z]{{2,}}\b"
    # Spelled " at ": a plain "." counts only before a common ending, so a fast-typed
    # "looked at roof.Photos fine" is not taken for an email; "dot" or "[dot]" always counts.
    rf"|[\w.+-]+\sat\s[\w-]+(?:{_DOT}[\w-]+)*"
    rf"(?:{_WORD_DOT}[a-z]{{2,}}|\.(?:{_ENDINGS}))\b"
    # Seven or more digits spelled out: "five five five one two three four".
    rf"|\b{_DIGIT_WORD}(?:[\s,-]+{_DIGIT_WORD}){{6,}}\b",
    re.IGNORECASE,
)
CONTACT_REFUSED = (
    "Nothing was recorded. Take out the phone number or email, then pick a reason again."
)


def _as_checked(note: str) -> str:
    """The note as the contact check reads it: look-alike characters folded (full-width digits,
    other dashes such as an en dash or a non-breaking hyphen become "-"), invisible format
    characters dropped so they can't split a number or an address, line breaks as spaces."""
    text = unicodedata.normalize("NFKC", note)
    text = "".join(
        "-" if unicodedata.category(ch) == "Pd" else " " if unicodedata.category(ch) == "Cc" else ch
        for ch in text
        if unicodedata.category(ch) != "Cf"
    )
    return " ".join(text.split())


class ContactInNote(Exception):
    """The note holds a phone number or email: refused with words that say how to fix it.

    Raised only after the access check and the claim check pass, so it reveals nothing.
    """

    def __init__(self) -> None:
        super().__init__(CONTACT_REFUSED)


NOT_ADJUSTER = "Only adjusters can turn down a draft. Nothing was recorded."


class NotAdjuster(Exception):
    """A person who may view the claim, but isn't an adjuster: plain words, nothing revealed."""

    def __init__(self) -> None:
        super().__init__(NOT_ADJUSTER)


class Refused(Exception):
    """Not allowed, or no such claim: the same words either way, so nothing is revealed."""

    def __init__(self) -> None:
        super().__init__(REFUSED)


def record_draft_discarded(
    repos: Repositories, actor_id: str, claim_number: str, reason: str, note: str = ""
) -> dict:
    # Only adjusters see the Next step panel, so only an adjuster can turn a draft down.
    actor = repos.get_actor(actor_id)
    if not _allowed(repos, actor_id) or actor is None:
        raise Refused()
    if actor.role is not Role.ADJUSTER:
        # They may view this claim, so "isn't available" would be untrue: say who can do it.
        raise NotAdjuster()
    # T23: a known reason is required; the note is optional and short. Same refusal either way.
    # Control and direction-changing characters (NUL, line breaks, right-to-left override) can't
    # be seen but can fake a line in a log or flip text on screen: they become spaces.
    raw_note = note
    note = "".join(" " if unicodedata.category(ch) in ("Cc", "Cf") else ch for ch in note)
    note = " ".join(note.split())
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
    if CONTACT_IN_NOTE.search(_as_checked(raw_note)):
        raise ContactInNote()
    details = {"missing_items": [item.code for item in check.items], "reason": reason}
    now = utc_now()
    with transaction(repos.database_path) as connection:
        # A double click or a resent form within a few seconds is the same turn-down: the same
        # person, claim and reason count once, with or without a note. One turn-down keeps at most
        # one note: a note on the resend is kept only if the first send had none, so a retry never
        # loses a note, never changes the counts, and the claim page never shows an extra one.
        since = (
            (datetime.now(UTC) - timedelta(seconds=DOUBLE_SUBMIT_SECONDS))
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
        repeat = connection.execute(
            "SELECT 1 FROM audit_log WHERE action = ? AND actor_id = ? AND entity_id = ?"
            " AND json_extract(details_json, '$.reason') = ? AND created_at >= ? LIMIT 1",
            (ACTION, actor_id, claim["claim_number"], reason, since),
        ).fetchone()
        if repeat and note:
            # This turn-down already has its note: keep the first one, add nothing.
            if connection.execute(
                "SELECT 1 FROM discard_notes WHERE claim_number = ? AND actor_id = ?"
                " AND reason = ? AND created_at >= ? LIMIT 1",
                (claim["claim_number"], actor_id, reason, since),
            ).fetchone():
                note = ""
        if not repeat:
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
    older = 0
    for row in rows:
        if row["reason"] in counts:
            counts[row["reason"]] = row["n"]
        elif row["reason"] is None:
            older += row["n"]
    result = [(REASONS[code], n) for code, n in counts.items()]
    if older:  # T22 turn-downs from before T23 had no reason: count them, don't drop them
        result.append((NO_REASON, older))
    return result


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
