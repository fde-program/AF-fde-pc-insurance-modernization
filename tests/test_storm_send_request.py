"""T37: the request for a missing photo or paper goes to the customer by itself, within limits."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from app.domain import Actor, Role
from app.services import storm_requests
from app.storm_pipeline import holds, send_request
from app.storm_pipeline.config import RequestLimits
from app.storm_pipeline.request_draft import TEMPLATE, item_key
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import job_runner, report
from tests.storm_support import (
    FakeModel,
    copy_db,
    findings,
    job_rows,
    make_deps,
    mask_into,
    queue_reply,
    queue_report,
    run,
)

DAYLIGHT = "a photo of the west wall siding in daylight"
KEY = item_key(DAYLIGHT)
NINE_AM = datetime(2026, 11, 6, 14, 0, tzinfo=UTC)  # 9 AM in Detroit (EST)
THEO = Actor("theo.martin", "Theo Martin", Role.TECHNICAL_LEAD, "Technical lead")


class Clock:
    def __init__(self, at: datetime):
        self.at = at

    def __call__(self) -> datetime:
        return self.at


@pytest.fixture
def desk(tmp_path, desk_db):
    return copy_db(desk_db, tmp_path)


def _deps(tmp_path, masked12, desk, at=NINE_AM, **kw):
    clock = Clock(at)
    deps = make_deps(
        tmp_path,
        masked12,
        app_db=desk,
        model=FakeModel(masked12[0]),
        clock=clock,
        outbox_dir=tmp_path / "outbox",
        **kw,
    )
    return deps, clock


def _outbox(deps):
    return sorted(p.name for p in deps.outbox_dir.glob("*.txt")) if deps.outbox_dir.exists() else []


def _records(desk, claim="RB-7811"):
    conn = sqlite3.connect(desk)
    conn.row_factory = sqlite3.Row
    audit = conn.execute(
        "SELECT actor_id, action, details_json, created_at FROM audit_log"
        " WHERE entity_type = 'storm_request' AND entity_id = ? ORDER BY id",
        (claim,),
    ).fetchall()
    events = conn.execute(
        "SELECT e.event_type, e.note, e.actor_id, e.created_at FROM claim_events e"
        " JOIN fnol_submissions s ON s.claim_id = e.claim_id"
        " WHERE s.submission_id = ? AND e.actor_id = 'storm.pipeline' ORDER BY e.id",
        (claim,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in audit], [dict(r) for r in events]


def test_rb7811_at_9am_sends_one_request_from_the_template_and_records_it(tmp_path, masked12, desk):
    deps, _ = _deps(tmp_path, masked12, desk)
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    assert states[1]["steps_ran"][-3:] == ["request_draft", "write_findings", "send_request"]
    (sent,) = [s for s in states[1]["sends"] if s["status"] == "sent"]
    assert sent["item"] == DAYLIGHT and sent["template_id"] == "photo-in-daylight"
    (name,) = _outbox(deps)
    text = (deps.outbox_dir / name).read_text().strip()
    assert text == TEMPLATE.format(submission_id="RB-7811", item=DAYLIGHT)
    audit, events = _records(desk)
    sent_audit = [a for a in audit if a["action"] == "storm.request_sent"]
    sent_events = [e for e in events if e["event_type"] == "storm.request_sent"]
    assert len(sent_audit) == 1 and len(sent_events) == 1
    assert sent_audit[0]["actor_id"] == "storm.pipeline"
    assert '"template_id": "photo-in-daylight"' in sent_audit[0]["details_json"]
    assert sent_audit[0]["created_at"] == NINE_AM.isoformat()
    assert sent_events[0]["note"].startswith("photo-in-daylight: " + DAYLIGHT)
    page = findings(deps, "RB-7811")[f"draft:{KEY}"]["text"]
    assert page.startswith("Request sent to the customer by the storm review")


def _crash_once(where):
    crashed = []

    def fault(at):
        if at == where and not crashed:
            crashed.append(at)
            raise RuntimeError(f"died at {at}")

    return fault, crashed


def test_a_crash_after_the_send_sends_nothing_more_and_records_nothing_more(
    tmp_path, masked12, desk
):
    fault, crashed = _crash_once("send_request:sent")
    deps, _ = _deps(tmp_path, masked12, desk, fault=fault)
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    assert crashed and job_rows(deps)[0]["status"] == "done"
    assert len(_outbox(deps)) == 1
    assert [s["status"] for s in states[1]["sends"]] == ["already_sent"]
    audit, events = _records(desk)
    assert [a["action"] for a in audit] == ["storm.request_send_requested", "storm.request_sent"]
    assert len(events) == 2


def test_a_crash_between_about_to_send_and_sent_is_needs_check_never_resent(
    tmp_path, masked12, desk
):
    fault, crashed = _crash_once("send_request:written")
    deps, _ = _deps(tmp_path, masked12, desk, fault=fault)
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    assert crashed
    assert [s["status"] for s in states[1]["sends"]] == ["needs_check"]
    assert len(_outbox(deps)) == 1  # the one that may have gone; never a second
    page = findings(deps, "RB-7811")
    assert "may or may not have gone out" in page[f"request-check:{KEY}"]["text"]
    # A later job on the same claim doesn't send it again either.
    job_runner.enqueue("RB-7811", "wake", "wake:2026-11-08", {}, deps.report_db)
    _, states = run(deps)
    assert [s["status"] for s in states[2]["sends"]] == ["needs_check"]
    assert len(_outbox(deps)) == 1


def test_the_photo_arriving_first_withdraws_the_request_and_sends_nothing(tmp_path, masked12, desk):
    ten_pm = NINE_AM + timedelta(hours=13)
    deps, clock = _deps(tmp_path, masked12, desk, at=ten_pm)
    queue_report(deps, "RB-7811")
    run(deps)  # 10 PM: quiet hours, held back
    assert _outbox(deps) == []
    queue_reply(deps, "RB-7811", 1)  # brings P25 before the morning
    clock.at = NINE_AM + timedelta(days=1)
    _, states = run(deps)
    assert "send_request" in states[2]["steps_ran"]
    assert states[2]["sends"] == [] or all(s["status"] != "sent" for s in states[2]["sends"])
    assert _outbox(deps) == []
    assert Store(deps.store_path).drafts("RB-7811")[KEY]["status"] == "withdrawn"


def test_the_same_item_asked_10_hours_ago_is_held_back_and_recorded(tmp_path, masked12, desk):
    deps, clock = _deps(tmp_path, masked12, desk)
    queue_report(deps, "RB-7811")
    run(deps)
    clock.at = NINE_AM + timedelta(hours=10)
    job_runner.enqueue("RB-7811", "wake", "wake:2026-11-06", {}, deps.report_db)
    _, states = run(deps)
    (held,) = states[2]["sends"]
    assert held["status"] == "held_back" and held["rule"] == "asked within 48 hours"
    assert len(_outbox(deps)) == 1
    audit, _ = _records(desk)
    assert [a["action"] for a in audit] == [
        "storm.request_send_requested",
        "storm.request_sent",
        "storm.request_held_back",
    ]
    assert "asked within 48 hours" in audit[2]["details_json"]


def _seed_sends(deps, items_and_times):
    store = Store(deps.store_path)
    for n, (key, at) in enumerate(items_and_times):
        store.save_plan(f"seed-{n}", "RB-7811", key, key, "send", f"seed:{n}", at.isoformat())


@pytest.mark.parametrize(
    ("seeded", "at", "rule"),
    [
        (
            [("other-a", NINE_AM - timedelta(hours=1))],
            NINE_AM,
            "1 request already today",
        ),
        ([], NINE_AM + timedelta(hours=13), "quiet hours (8 PM to 8 AM); waits for the morning"),
        (
            [(KEY, NINE_AM - timedelta(days=d)) for d in (9, 6, 3)],
            NINE_AM,
            "3 requests on this claim already; an adjuster takes over",
        ),
        (
            [
                ("other-a", NINE_AM - timedelta(days=5)),
                ("other-b", NINE_AM - timedelta(days=4)),
                ("other-c", NINE_AM - timedelta(days=3)),
            ],
            NINE_AM,
            "3 requests on this claim already; an adjuster takes over",
        ),
    ],
    ids=["second-today", "10pm", "three-for-one-item", "three-for-different-items"],
)
def test_each_limit_holds_the_request_back_and_is_named(tmp_path, masked12, desk, seeded, at, rule):
    deps, _ = _deps(tmp_path, masked12, desk, at=at)
    _seed_sends(deps, seeded)
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    (held,) = states[1]["sends"]
    assert held["status"] == "held_back" and held["rule"] == rule
    assert _outbox(deps) == []
    audit, events = _records(desk)
    assert len(audit) == 1 and rule in audit[0]["details_json"] and len(events) == 1


def test_limits_live_in_one_config_place():
    limits = RequestLimits()
    assert (limits.per_claim_per_day, limits.same_item_hours, limits.per_claim_total) == (1, 48, 3)
    assert (limits.quiet_from_hour, limits.quiet_until_hour) == (20, 8)


def test_an_open_flag_holds_every_request_for_the_adjuster(tmp_path, masked12, desk):
    deps, _ = _deps(tmp_path, masked12, desk)
    report.save_findings(
        "RB-7811",
        [
            {
                "id": "same-number-two-totals:INV-1",
                "kind": "fraud_flag",
                "step": "paper_checks",
                "text": "x",
                "source": "y",
            }
        ],
        db=deps.report_db,
    )
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    (held,) = states[1]["sends"]
    assert held["rule"] == "a flag is open; the request waits for the adjuster"
    assert _outbox(deps) == []


def test_rb7833s_two_totals_flag_keeps_its_requests_with_the_adjuster(tmp_path, desk_db):
    from app.config import Settings
    from scripts import claims_set

    desk = copy_db(desk_db, tmp_path)
    settings = Settings(database_path=desk, outbox_ledger_path=tmp_path / "ledger.log")
    claims_set.storm(settings, claims_set.DEFAULT_SET, "practice", papers=False)
    masked = mask_into(tmp_path / "m", ["RB-7833"])
    deps, _ = _deps(tmp_path, masked, desk)
    queue_report(deps, "RB-7833", "2026-11-14")  # both INV-3105 copies on file
    _, states = run(deps)
    assert any(f.startswith("same-number-two-totals") for f in findings(deps, "RB-7833"))
    assert "send_request" in states[1]["steps_ran"]
    assert all(s["status"] != "sent" for s in states[1]["sends"])
    assert _outbox(deps) == []


def test_the_storm_leads_switch_off_sends_nothing_and_the_draft_stays(tmp_path, masked12, desk):
    deps, _ = _deps(tmp_path, masked12, desk)
    assert holds.switch_sending(Store(deps.store_path), THEO, True).ok
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    (held,) = states[1]["sends"]
    assert held["rule"] == "sending switched off by the storm lead"
    assert _outbox(deps) == []
    assert "not sent (the adjuster sends it)" in findings(deps, "RB-7811")[f"draft:{KEY}"]["text"]
    assert Store(deps.store_path).switch_log() == []  # the model switch is separate
    assert Store(deps.store_path).sending_switched_off()


def test_the_send_step_sees_only_the_submission_id_and_the_missing_items(
    tmp_path, masked12, desk, monkeypatch
):
    seen = []
    real = send_request.send_requests

    def spy(view, thread, deps):
        seen.append(dict(view))
        return real(view, thread, deps)

    monkeypatch.setattr(send_request, "send_requests", spy)
    deps, _ = _deps(tmp_path, masked12, desk)
    queue_report(deps, "RB-7812")  # flags, a past claim and photos on this one
    queue_report(deps, "RB-7811")
    run(deps)
    assert len(seen) == 2 and all(set(v) == {"submission_id", "missing"} for v in seen)


def test_only_template_text_can_reach_the_outbox():
    for tid, _ in send_request.TEMPLATE_IDS:
        assert not send_request.NEVER.search(tid.replace("-", " "))
    assert not send_request.NEVER.search(TEMPLATE)
    tid, text = send_request.sendable_text("RB-7811", DAYLIGHT)
    assert tid == "photo-in-daylight"
    assert text == TEMPLATE.format(submission_id="RB-7811", item=DAYLIGHT)
    for bad in (
        "your deductible",
        "a photo of the roof and when will we pay",
        "Open claim on the same policy and part",  # a finding's text
        "a photo of the roof; your coverage limit applies",
    ):
        with pytest.raises(send_request.NotSendable):
            send_request.sendable_text("RB-7811", bad)


def test_a_claim_with_nothing_missing_sends_nothing(tmp_path, masked12, desk):
    deps, _ = _deps(tmp_path, masked12, desk)
    queue_report(deps, "RB-7802", "2026-11-30")
    _, states = run(deps)
    assert states[1]["steps_ran"][-1] == "send_request"
    assert states[1]["sends"] == []
    assert _outbox(deps) == []


def test_a_locked_desk_sends_nothing_and_the_job_waits_for_a_retry(
    tmp_path, masked12, desk, monkeypatch
):
    def locked(path):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(storm_requests, "transaction", locked)
    deps, _ = _deps(tmp_path, masked12, desk)
    queue_report(deps, "RB-7811")
    run(deps)
    assert job_rows(deps)[0]["status"] != "done"
    assert _outbox(deps) == []
    conn = sqlite3.connect(deps.report_db)
    assert conn.execute("SELECT COUNT(*) FROM storm_sends").fetchone()[0] == 0
    conn.close()
