"""T37, Nadia's check (28 Dec): what the send records hold, proved by a test.

Every send, and every send a limit stopped, writes one claim_events row and one audit_log row under
`storm.pipeline`. Those rows may hold only the record key, the template id, the missing item, the
limit rule and the time: never the customer's name, address, claim narrative or the text that was
sent.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from app.storm_pipeline.request_draft import ASKABLE
from app.storm_pipeline.tools import job_runner
from tests.storm_support import (
    FakeModel,
    copy_db,
    make_deps,
    queue_report,
    run,
)

NINE_AM = datetime(2026, 11, 6, 14, 0, tzinfo=UTC)  # 9 AM in Detroit (EST)
ALLOWED_DETAILS = {"record_key", "template_id", "item", "rule"}


class Clock:
    def __init__(self, at: datetime):
        self.at = at

    def __call__(self) -> datetime:
        return self.at


@pytest.fixture
def desk(tmp_path, desk_db):
    return copy_db(desk_db, tmp_path)


def _customer(desk: str, claim: str) -> dict:
    conn = sqlite3.connect(desk)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT p.holder_name, p.property_address, c.summary, c.location, c.legacy_case_ref"
        " FROM fnol_submissions s JOIN claims c ON c.id = s.claim_id"
        " JOIN policies p ON p.id = c.policy_id WHERE s.submission_id = ?",
        (claim,),
    ).fetchone()
    conn.close()
    return dict(row)


def _pipeline_rows(desk: str) -> tuple[list[dict], list[dict]]:
    conn = sqlite3.connect(desk)
    conn.row_factory = sqlite3.Row
    audit = conn.execute(
        "SELECT * FROM audit_log WHERE actor_id = 'storm.pipeline' ORDER BY id"
    ).fetchall()
    events = conn.execute(
        "SELECT * FROM claim_events WHERE actor_id = 'storm.pipeline' ORDER BY id"
    ).fetchall()
    conn.close()
    return [dict(r) for r in audit], [dict(r) for r in events]


def test_send_records_hold_no_name_address_narrative_or_sent_text(tmp_path, masked12, desk):
    clock = Clock(NINE_AM)
    deps = make_deps(
        tmp_path,
        masked12,
        app_db=desk,
        model=FakeModel(masked12[0]),
        clock=clock,
        outbox_dir=tmp_path / "outbox",
    )
    queue_report(deps, "RB-7811")
    run(deps)  # 9 AM: one request sent
    clock.at = NINE_AM + timedelta(hours=10)
    job_runner.enqueue("RB-7811", "wake", "wake:2026-11-06", {}, deps.report_db)
    run(deps)  # same day: held back, and recorded

    audit, events = _pipeline_rows(desk)
    assert {a["action"] for a in audit} >= {"storm.request_sent", "storm.request_held_back"}
    assert len(events) == len(audit)

    sent_texts = [p.read_text().strip() for p in deps.outbox_dir.glob("*.txt")]
    assert sent_texts
    who = _customer(desk, "RB-7811")
    secrets = [who["holder_name"], *who["holder_name"].split(), who["property_address"]]
    secrets += [who["summary"], who["legacy_case_ref"], *sent_texts]
    secrets = [s for s in secrets if s and len(s) >= 4]

    for row in audit:
        details = json.loads(row["details_json"])
        assert set(details) == ALLOWED_DETAILS, details
        assert ASKABLE.match(details["item"]), details["item"]
    written = [json.dumps(a) for a in audit] + [json.dumps(e) for e in events]
    for text in written:
        for secret in secrets:
            assert secret not in text, "a send record holds customer or message text"
