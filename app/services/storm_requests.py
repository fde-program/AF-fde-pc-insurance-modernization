"""T37: record every request the storm review sends to a customer, or holds back, on the desk.

One `claim_events` row and one `audit_log` row, in one transaction, under the system account
`storm.pipeline` (kind "system", so it can never sign in). Ids and fixed labels only: the
template id, the missing item (built by our code from a fixed list), the limit rule and the
time; never free text. Each record has a key, and a key already recorded is not written again,
so a resumed job never records twice. The caller records first and sends after, so a send
never exists without its record; a locked desk raises and nothing is sent.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from app.db import transaction
from app.services.common import record_audit
from app.storm_pipeline.config import PIPELINE_ACTOR as STORM_PIPELINE_ACTOR

SYSTEM_ACTOR = (
    STORM_PIPELINE_ACTOR,
    "Storm review pipeline",
    "service_rep",
    "Storm review (system)",
    "system",
)


@dataclass(frozen=True)
class RequestRecord:
    record_key: str  # "attempt:", "sent:" or "needs_check:" + send key; "held:<job>:<item>"
    submission_id: str
    template_id: str
    item: str
    outcome: str  # "send_requested" (before the send), then "sent" or "needs_check"; "held_back"
    rule: str  # the limit rule that allowed or stopped it
    at: str


def record(desk_db: Path, entry: RequestRecord) -> bool:
    """Write the record unless this key is already there. False if it was (nothing written).

    Raises sqlite3.Error when the desk can't be written; the caller then sends nothing.
    """
    with transaction(desk_db) as conn:
        claim = conn.execute(
            "SELECT claim_id FROM fnol_submissions WHERE submission_id = ?",
            (entry.submission_id,),
        ).fetchone()
        if claim is None:
            raise sqlite3.IntegrityError("the claim isn't on the desk; nothing can be recorded")
        seen = conn.execute(
            "SELECT 1 FROM audit_log WHERE entity_type = 'storm_request' AND entity_id = ?"
            " AND json_extract(details_json, '$.record_key') = ?",
            (entry.submission_id, entry.record_key),
        ).fetchone()
        if seen:
            return False
        conn.execute(
            "INSERT OR IGNORE INTO actors(id, name, role, title, kind) VALUES (?, ?, ?, ?, ?)",
            SYSTEM_ACTOR,
        )
        action = f"storm.request_{entry.outcome}"
        conn.execute(
            "INSERT INTO claim_events(claim_id, event_type, from_status, to_status, note,"
            " actor_id, created_at) VALUES (?, ?, NULL, NULL, ?, ?, ?)",
            (
                claim["claim_id"],
                action,
                f"{entry.template_id}: {entry.item} ({entry.rule})",
                STORM_PIPELINE_ACTOR,
                entry.at,
            ),
        )
        record_audit(
            conn,
            actor_id=STORM_PIPELINE_ACTOR,
            action=action,
            entity_type="storm_request",
            entity_id=entry.submission_id,
            details={
                "record_key": entry.record_key,
                "template_id": entry.template_id,
                "item": entry.item,
                "rule": entry.rule,
            },
            created_at=entry.at,
        )
    return True
