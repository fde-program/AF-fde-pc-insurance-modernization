"""T33: holds only the setter lifts, and limits that send odd cases to a person."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient
from langgraph.graph import END, START, StateGraph

from app.auth import COOKIE_NAME, csrf_token
from app.domain import Actor, Role
from app.storm_pipeline import holds
from app.storm_pipeline.config import Limits
from app.storm_pipeline.graph import compile_graph
from app.storm_pipeline.runner import run_queue
from app.storm_pipeline.state import StormReview
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import job_runner
from tests.storm_support import (
    FakeModel,
    findings,
    job_rows,
    make_deps,
    nodes,
    queue_photo,
    queue_reply,
    queue_report,
    run,
)

ELI = Actor("eli.brooks", "Eli Brooks", Role.ADJUSTER, "Claims adjuster")
SAM = Actor("sam.other", "Sam Other", Role.ADJUSTER, "Claims adjuster")
THEO = Actor("theo.martin", "Theo Martin", Role.TECHNICAL_LEAD, "Technical lead")


def test_a_held_claim_stops_at_the_hold_check_with_no_call(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    assert holds.set_hold(Store(deps.store_path), ELI, "RB-7804", "Calling the customer").ok
    queue_photo(deps, "RB-7804", "STORM-04-P08")
    _, states = run(deps)
    assert states[1]["steps_ran"] == ["load", "hold_check"]
    assert model.calls == []
    assert findings(deps, "RB-7804") == {}


def test_another_adjuster_cant_lift_it_and_the_attempt_is_logged(tmp_path):
    store = Store(tmp_path / "pipeline.sqlite")
    holds.set_hold(store, ELI, "RB-7804", "Calling the customer")
    result = holds.lift_hold(store, SAM, "RB-7804")
    assert not result.ok and "Only the adjuster who set" in result.message
    assert store.active_hold("RB-7804")["set_by"] == "eli.brooks"
    refused = store.hold_log("RB-7804")[-1]
    assert refused["action"] == "lift_refused" and refused["actor"] == "sam.other"
    assert refused["at"]


def test_the_setter_lifts_it_and_the_next_job_runs_in_full(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    store = Store(deps.store_path)
    holds.set_hold(store, ELI, "RB-7804", "Calling the customer")
    queue_photo(deps, "RB-7804", "STORM-04-P08")
    run(deps)
    assert holds.lift_hold(store, ELI, "RB-7804").ok
    assert [r["action"] for r in store.hold_log("RB-7804")] == ["set", "lift"]
    queue_photo(deps, "RB-7804", "STORM-04-P09")
    _, states = run(deps)
    assert nodes(states[2]["steps_ran"])[-1] == "write_findings"
    assert sorted(model.looked_at()) == ["STORM-04-P08", "STORM-04-P09"]


def test_a_held_claims_reply_job_stops_at_the_hold_check_too(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    holds.set_hold(Store(deps.store_path), ELI, "RB-7811", "Waiting on the roofer")
    queue_reply(deps, "RB-7811", 1)
    _, states = run(deps)
    assert states[1]["steps_ran"] == ["load", "hold_check"]
    assert model.calls == []


def test_a_storm_lead_cant_lift_an_adjusters_hold(tmp_path):
    store = Store(tmp_path / "pipeline.sqlite")
    holds.set_hold(store, ELI, "RB-7804", "Calling the customer")
    assert not holds.lift_hold(store, THEO, "RB-7804").ok
    assert not holds.set_hold(store, THEO, "RB-7805", "mine").ok


@pytest.fixture
def desk(app, tmp_path):
    app.state.storm_store_path = tmp_path / "pipeline.sqlite"
    app.state.storm_report_db = tmp_path / "storm.sqlite"
    with TestClient(app) as client:
        yield client, Store(app.state.storm_store_path), app.state.settings.session_secret


def _as(client, actor_id):
    client.cookies.set(COOKIE_NAME, actor_id)


def test_no_sign_in_or_a_bad_token_changes_nothing_and_logs_nothing(desk):
    client, store, secret = desk
    assert client.post("/storm/claims/RB-7804/hold", data={"reason": "x"}).status_code == 401
    _as(client, "eli.brooks")
    bad = client.post("/storm/claims/RB-7804/hold", data={"reason": "x", "csrf": "0" * 64})
    assert bad.status_code == 403
    assert store.active_hold("RB-7804") is None and store.hold_log("RB-7804") == []
    _as(client, "maya.chen")
    token = csrf_token(secret, "maya.chen")
    refused = client.post("/storm/claims/RB-7804/hold", data={"reason": "x", "csrf": token})
    assert refused.status_code == 403
    assert store.active_hold("RB-7804") is None and store.hold_log("RB-7804") == []


def test_an_adjuster_sets_and_lifts_a_hold_through_the_desk(desk):
    client, store, secret = desk
    _as(client, "eli.brooks")
    token = csrf_token(secret, "eli.brooks")
    ok = client.post("/storm/claims/RB-7804/hold", data={"reason": "On the phone", "csrf": token})
    assert ok.status_code == 200 and store.active_hold("RB-7804")["set_by"] == "eli.brooks"
    lifted = client.post("/storm/claims/RB-7804/release", data={"csrf": token})
    assert lifted.status_code == 200 and store.active_hold("RB-7804") is None


def test_the_model_switch_makes_photo_look_call_nothing_and_is_logged(desk, tmp_path, masked12):
    client, store, secret = desk
    _as(client, "theo.martin")
    answer = client.post(
        "/storm/model", data={"off": "1", "csrf": csrf_token(secret, "theo.martin")}
    )
    assert answer.status_code == 200
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    deps.store_path = store.path
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    assert "photo_look:STORM-02-P04" in states[1]["steps_ran"]
    assert model.calls == []
    switch = store.switch_log()[-1]
    assert switch["action"] == "model_off" and switch["actor"] == "theo.martin"


def _extra_photos(deps, claim, photo_ids):
    store = Store(deps.store_path)
    for pid in photo_ids:
        store.add_evidence(claim, "photo", pid)


def test_five_photos_give_four_looks_and_the_fifth_goes_to_a_person(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    _extra_photos(deps, "RB-7812", ["STORM-01-P02"])
    queue_report(deps, "RB-7812")
    _, states = run(deps)
    steps = states[1]["steps_ran"]
    assert nodes(steps).count("photo_look") == 4 and "limits" in steps
    assert len(model.calls) == 4
    assert states[1]["over_cap"] == ["STORM-01-P02"]
    assert "STORM-01-P02" in findings(deps, "RB-7812")["needs-person:over-cap"]["text"]


def test_over_budget_the_second_photo_is_not_sent(tmp_path, masked12):
    model = FakeModel(masked12[0], tokens=(14_900, 100))
    deps = make_deps(tmp_path, masked12, model=model, limits=Limits(max_concurrency=1))
    queue_report(deps, "RB-7807")  # two photos
    _, states = run(deps)
    assert len(model.calls) == 1
    steps = nodes(states[1]["steps_ran"])
    assert steps.index("limits") + 1 == steps.index("needs_person")
    assert "over budget" in findings(deps, "RB-7807")["needs-person:over-budget"]["text"]


def test_over_budget_no_later_job_starts_a_call(tmp_path, masked12):
    model = FakeModel(masked12[0], tokens=(14_900, 100))
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")
    run(deps)
    queue_reply(deps, "RB-7802", 1)  # brings P05
    _, states = run(deps)
    assert model.looked_at() == ["STORM-02-P04"]
    look = {x["photo_id"]: x for x in states[2]["photo_looks"]}["STORM-02-P05"]
    assert look["why_not"] == "over budget"


def test_at_most_four_looks_are_in_flight(tmp_path, masked12):
    model = FakeModel(masked12[0], delay=0.2)
    deps = make_deps(tmp_path, masked12, model=model, limits=Limits(photos_per_run=6))
    _extra_photos(deps, "RB-7812", ["STORM-01-P02", "STORM-01-P03"])
    queue_report(deps, "RB-7812")
    _, states = run(deps)
    assert nodes(states[1]["steps_ran"]).count("photo_look") == 6
    assert model.max_in_flight == 4


def test_unreadable_holds_store_means_held(tmp_path, masked12, monkeypatch):
    def broken(self, claim):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(Store, "active_hold", broken)
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    assert states[1]["steps_ran"] == ["load", "hold_check"]
    assert "can't be read" in states[1]["note"]
    assert model.calls == []


def test_a_loop_stops_at_the_recursion_limit_and_the_claim_goes_to_a_person(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)

    def spin(state):
        return {"steps_ran": ["spin"]}

    loop = StateGraph(StormReview)
    loop.add_node("spin", spin)
    loop.add_edge(START, "spin")
    loop.add_conditional_edges("spin", lambda s: "spin", ["spin", END])
    runner = job_runner.JobRunner(
        lambda saver: compile_graph(loop, saver, deps), db=deps.report_db, max_attempts=1
    )
    job_runner.enqueue("RB-7802", "report", "report:RB-7802", {}, deps.report_db)
    try:
        summary = run_queue(deps, runner)
    finally:
        runner.close()
    assert summary["failed"] == [1]
    assert "GraphRecursionError" in job_rows(deps)[0]["last_error"]
    assert "Recursion limit of 25" in job_rows(deps)[0]["last_error"]
    page = findings(deps, "RB-7802")
    assert page["background-check-failed"]["text"].endswith("look at it by hand.")
