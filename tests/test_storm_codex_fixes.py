"""Fixes from the Codex review of T37/T38: plans keyed by claim, the send record never claims
"sent" before it is, history read up to the report's own loss date, and the not-in-force note."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from app.storm_pipeline import facts, graph, send_request
from app.storm_pipeline.request_draft import TEMPLATE
from tests.storm_support import (
    FakeModel,
    copy_db,
    findings,
    make_deps,
    queue_report,
    run,
)

NINE_AM = datetime(2026, 11, 6, 14, 0, tzinfo=UTC)
ITEM = "a photo of the west wall siding in daylight"


def _audit(desk):
    conn = sqlite3.connect(desk)
    rows = conn.execute(
        "SELECT entity_id, action FROM audit_log WHERE entity_type = 'storm_request' ORDER BY id"
    ).fetchall()
    conn.close()
    return rows


def test_two_claims_on_one_thread_with_the_same_item_get_their_own_plans(
    tmp_path, masked12, desk_db
):
    desk = copy_db(desk_db, tmp_path)
    deps = make_deps(tmp_path, masked12, app_db=desk, clock=lambda: NINE_AM)
    first = send_request.send_requests(
        {"submission_id": "RB-7811", "missing": [ITEM]}, "job-1", deps
    )
    second = send_request.send_requests(
        {"submission_id": "RB-7807", "missing": [ITEM]}, "job-1", deps
    )
    assert first[0]["send_key"] == "RB-7811:request:a-photo-of-the-west-wall-siding-in-daylight:1"
    assert second[0]["send_key"].startswith("RB-7807:request:")
    texts = sorted(p.read_text().strip() for p in deps.outbox_dir.glob("*.txt"))
    assert texts == sorted(
        TEMPLATE.format(submission_id=s, item=ITEM) for s in ("RB-7807", "RB-7811")
    )
    assert _audit(desk) == [
        ("RB-7811", "storm.request_send_requested"),
        ("RB-7811", "storm.request_sent"),
        ("RB-7807", "storm.request_send_requested"),
        ("RB-7807", "storm.request_sent"),
    ]


def test_a_send_cut_off_mid_way_is_recorded_as_needs_check_never_as_sent(
    tmp_path, masked12, desk_db
):
    desk = copy_db(desk_db, tmp_path)
    crashed = []

    def fault(where):
        if where == "send_request:written" and not crashed:
            crashed.append(where)
            raise RuntimeError("died between about to send and sent")

    deps = make_deps(
        tmp_path,
        masked12,
        app_db=desk,
        model=FakeModel(masked12[0]),
        clock=lambda: NINE_AM,
        fault=fault,
    )
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    assert crashed and [s["status"] for s in states[1]["sends"]] == ["needs_check"]
    actions = [a for _, a in _audit(desk)]
    assert actions == ["storm.request_send_requested", "storm.request_needs_check"]
    assert "storm.request_sent" not in actions


def test_history_is_read_up_to_the_reports_own_loss_date(tmp_path, masked12, desk_db, monkeypatch):
    desk = copy_db(desk_db, tmp_path)
    real_report = facts.report_for

    def earlier_loss(files, sub):
        report = real_report(files, sub)
        return {**report, "dtIncident": "06012026"} if report else report

    asked = []
    real_history = graph.desk_history

    def spy(path, policy, before):
        asked.append(before)
        return real_history(path, policy, before)

    monkeypatch.setattr(facts, "report_for", earlier_loss)
    monkeypatch.setattr(graph, "desk_history", spy)
    deps = make_deps(tmp_path, masked12, app_db=desk)
    queue_report(deps, "RB-7812")
    _, states = run(deps)
    assert states[1]["loss_date"] == "2026-06-01"
    assert asked == ["2026-06-01"]  # not the storm date
    # RB-7812's past roof claim is dated 14 Jun, after a 1 Jun loss: no longer "past".
    assert not [f for f in findings(deps, "RB-7812") if f.startswith("past-claim-same-part")]


def test_a_policy_not_in_force_on_the_loss_date_gets_a_note_never_not_covered(
    tmp_path, masked12, desk_db
):
    desk = copy_db(desk_db, tmp_path)
    conn = sqlite3.connect(desk)
    policy_id = conn.execute(
        "SELECT c.policy_id FROM fnol_submissions s JOIN claims c ON c.id = s.claim_id"
        " WHERE s.submission_id = 'RB-7802'"
    ).fetchone()[0]
    conn.execute("DELETE FROM fnol_submissions WHERE submission_id = 'RB-7802'")  # not loaded
    conn.execute("UPDATE policies SET effective_date = '2026-11-15' WHERE id = ?", (policy_id,))
    conn.commit()
    conn.close()
    deps = make_deps(tmp_path, masked12, app_db=desk)
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    note = findings(deps, "RB-7802")["policy-note:not-in-force"]["text"]
    assert note == (
        "The desk's copy of the policy doesn't show it in force on 2026-10-29; the adjuster checks."
    )
    assert "covered" not in note.lower()
    assert "send_request" in states[1]["steps_ran"]


def test_a_store_from_before_the_claim_key_carries_its_plans_over_once(tmp_path, masked12):
    from app.storm_pipeline.store import Store

    path = tmp_path / "pipeline.sqlite"
    conn = sqlite3.connect(path)
    conn.execute(  # the table as commit 3954876 made it
        "CREATE TABLE request_plans (thread TEXT NOT NULL, claim TEXT NOT NULL,"
        " item_key TEXT NOT NULL, item TEXT NOT NULL, decision TEXT NOT NULL, send_key TEXT,"
        " at TEXT NOT NULL, PRIMARY KEY (thread, item_key))"
    )
    key = "a-photo-of-the-west-wall-siding-in-daylight"
    at = datetime(2026, 11, 6, 4, 0, tzinfo=UTC).isoformat()  # 10 hours before 9 AM
    conn.execute(
        "INSERT INTO request_plans VALUES ('job-1', 'RB-7811', ?, ?, 'send', ?, ?)",
        (key, ITEM, f"RB-7811:request:{key}:1", at),
    )
    conn.commit()
    conn.close()
    store = Store(path)
    assert [p["send_key"] for p in store.planned_sends("RB-7811")] == [f"RB-7811:request:{key}:1"]
    assert store.plan("job-1", "RB-7811", key)["decision"] == "send"
    Store(path).planned_sends("RB-7811")  # opening it again must not copy the row twice
    assert len(Store(path).planned_sends("RB-7811")) == 1
    deps = make_deps(tmp_path, masked12, clock=lambda: NINE_AM)  # same store path
    reason = send_request.item_gate(deps, Store(path), "RB-7811", key, NINE_AM)
    assert reason == "asked within 48 hours"  # the old send counts toward the limits
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT COUNT(*) FROM request_plans").fetchone()[0] == 1  # kept
    conn.close()
