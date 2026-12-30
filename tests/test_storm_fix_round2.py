"""Week 4 second fix round: no paid call before the labels are checked, the runner's meter
after a crash, a hold and its audit row never split, and a bad reply never asked twice."""

from __future__ import annotations

import sqlite3
import threading
import time

import pytest

from app.domain import Actor, Role
from app.services import storm_holds as service
from app.storm_pipeline import store as store_mod
from app.storm_pipeline.config import Deps
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import job_runner
from tests.storm_support import (
    FakeModel,
    copy_db,
    findings,
    job_rows,
    make_deps,
    queue_report,
    run,
)

ELI = Actor("eli.brooks", "Eli Brooks", Role.ADJUSTER, "Claims adjuster")


# ---- S-B: no trust file, no model call --------------------------------------------------------


def test_with_no_trust_file_the_model_is_not_called_and_the_photo_goes_to_a_person(
    tmp_path, masked12
):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model, trust_file=tmp_path / "absent.json")
    queue_report(deps, "RB-7807")
    _, states = run(deps)
    assert model.calls == []
    assert Store(deps.store_path).calls("RB-7807") == []
    assert {look["why_not"] for look in states[1]["photo_looks"]} == {
        "labels not yet checked on known answers"
    }
    page = findings(deps, "RB-7807")
    assert "needs-person:labels-not-checked:STORM-07-P15" in page
    assert (
        "aren't checked on known answers yet"
        in (page["needs-person:labels-not-checked:STORM-07-P15"]["text"])
    )


# ---- S-A: the runner's meter hears about a call cut off by a crash ---------------------------


def test_a_crash_after_the_call_is_recorded_still_reaches_the_runners_meter(tmp_path, masked12):
    crashed = []

    def fault(where):
        if where == "photo_look:recorded" and not crashed:
            crashed.append(where)
            raise RuntimeError("died after the call was recorded")

    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model, fault=fault)
    queue_report(deps, "RB-7802")
    run(deps)
    assert crashed and job_rows(deps)[0]["status"] == "done"
    assert len(model.calls) == 1
    spend = job_runner.claim_spend("RB-7802", db=deps.report_db)
    assert spend["calls"] == 1
    assert spend["input_tokens"] + spend["output_tokens"] == 1_900
    assert all(r["runner_reported"] == 1 for r in Store(deps.store_path).calls("RB-7802"))


def test_without_a_crash_each_call_reaches_the_meter_once(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7807")
    run(deps)
    spend = job_runner.claim_spend("RB-7807", db=deps.report_db)
    assert spend["calls"] == 2 and spend["input_tokens"] == 3_600


# ---- nit: a bad reply is cached, so a crash after it doesn't ask again -----------------------


def test_a_discarded_reply_is_not_asked_again_after_a_crash(tmp_path, masked12):
    crashed = []

    def fault(where):
        if where == "photo_look:recorded" and not crashed:
            crashed.append(where)
            raise RuntimeError("died after the call was recorded")

    model = FakeModel(masked12[0], reply_text="I think it shows a roof.")
    deps = make_deps(tmp_path, masked12, model=model, fault=fault)
    queue_report(deps, "RB-7802")
    run(deps)
    assert crashed and len(model.calls) == 1
    page = findings(deps, "RB-7802")
    assert "needs-person:reply-discarded:STORM-02-P04" in page


# ---- nit: the "first call goes alone" wait is measured in seconds -----------------------------


def test_the_first_call_wait_is_time_based_not_wake_up_count(tmp_path, monkeypatch):
    monkeypatch.setattr(store_mod, "PROBE_WAIT_SECONDS", 0.5)
    store = Store(tmp_path / "pipeline.sqlite")
    first = store.reserve("RB-7801", 20_000, 2_000)  # the probe, never measured
    stop = threading.Event()

    def other_claims_wake_everyone():
        while not stop.is_set():
            store.release("RB-7899", 0)  # notify_all, for another claim
            time.sleep(0.01)

    noise = threading.Thread(target=other_claims_wake_everyone)
    noise.start()
    try:
        started = time.monotonic()
        second = store.reserve("RB-7801", 20_000, 2_000)
        waited = time.monotonic() - started
    finally:
        stop.set()
        noise.join()
        store.release("RB-7801", first)
        if second:
            store.release("RB-7801", second)
    assert waited >= 0.45  # many wake-ups did not cut the wait short


# ---- S-C: a hold and its audit row never split ------------------------------------------------


@pytest.fixture
def places(tmp_path, desk_db):
    return service.Places(
        Store(tmp_path / "pipeline.sqlite"),
        copy_db(desk_db, tmp_path),
        Deps().fixtures,
        tmp_path / "storm.sqlite",
    )


def _audit_rows(db):
    conn = sqlite3.connect(db)
    rows = conn.execute(
        "SELECT action, entity_id FROM audit_log WHERE action LIKE 'storm.%' ORDER BY id"
    ).fetchall()
    conn.close()
    return rows


def _locked(monkeypatch, after: int = 0):
    """The desk database is locked from the (after+1)th audit write on."""
    real = service.transaction
    count = {"n": 0}

    def maybe_locked(path):
        count["n"] += 1
        if count["n"] > after:
            raise sqlite3.OperationalError("database is locked")
        return real(path)

    monkeypatch.setattr(service, "transaction", maybe_locked)


def test_a_locked_desk_means_no_hold_and_nothing_changed(places, monkeypatch):
    _locked(monkeypatch)
    result = service.set_hold(places, ELI, "RB-7804", "Calling the customer")
    assert not result.ok and result.status == 503
    assert places.store.active_hold("RB-7804") is None
    assert places.store.hold_log("RB-7804") == []


def test_a_desk_locked_after_the_first_audit_row_still_leaves_a_trail(places, monkeypatch):
    _locked(monkeypatch, after=1)
    assert service.set_hold(places, ELI, "RB-7804", "Calling the customer").ok
    assert _audit_rows(places.desk_db) == [("storm.hold_set_requested", "RB-7804")]
    pending = places.store.hold_log("RB-7804")[-1]
    assert pending["action"] == "audit_pending" and pending["reason"] == "storm.hold_set"


def test_a_lift_is_requeued_even_when_the_outcome_audit_row_fails(places, monkeypatch):
    assert service.set_hold(places, ELI, "RB-7804", "Calling the customer").ok
    _locked(monkeypatch, after=1)  # the lift's requested row goes in, its outcome doesn't
    assert service.lift_hold(places, ELI, "RB-7804").ok
    assert places.store.active_hold("RB-7804") is None
    assert [j["event_kind"] for j in job_runner.status(places.runner_db)["jobs"]] == ["lift"]
    assert ("storm.hold_lift_requested", "RB-7804") in _audit_rows(places.desk_db)
    assert places.store.hold_log("RB-7804")[-1]["action"] == "audit_pending"


def test_a_locked_desk_blocks_a_lift_and_the_switch_with_nothing_changed(places, monkeypatch):
    assert service.set_hold(places, ELI, "RB-7804", "Calling the customer").ok
    _locked(monkeypatch)
    assert service.lift_hold(places, ELI, "RB-7804").status == 503
    assert places.store.active_hold("RB-7804")["set_by"] == "eli.brooks"
    theo = Actor("theo.martin", "Theo Martin", Role.TECHNICAL_LEAD, "Technical lead")
    assert service.switch_model(places, theo, True).status == 503
    assert places.store.switch_log() == []
