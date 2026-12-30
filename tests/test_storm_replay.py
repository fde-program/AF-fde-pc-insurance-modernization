"""T36: a storm morning replayed with the model off, then one photo dropped in live."""

from __future__ import annotations

import re

import pytest

from app.storm_pipeline import replay, request_draft
from app.storm_pipeline.store import Store
from tests.storm_support import FakeModel, job_rows, make_deps, nodes, run

CHECKS = ["complete", "paper_checks", "history_checks", "instruction_check", "report_match"]
FULL_ROUTE = ["load", "hold_check", "photo_gate", "reported_part", "photo_facts"]


@pytest.fixture
def morning(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    queued = replay.queue_morning(deps)
    summary, states = run(deps)
    return deps, queued, summary, states


def test_every_job_finishes_and_takes_the_route_for_its_event_kind(morning):
    deps, queued, summary, states = morning
    assert queued and not summary["failed"] and not summary["capped"]
    assert {row["status"] for row in job_rows(deps)} <= {"done", "waiting"}
    kinds = {state["event_kind"] for state in states.values()}
    assert kinds == {"report", "paper", "reply", "wake"}
    for state in states.values():
        steps = nodes(state["steps_ran"])
        assert steps[: len(FULL_ROUTE)] == FULL_ROUTE, steps
        positions = [steps.index(s) for s in CHECKS + ["limits", "request_draft", "write_findings"]]
        assert positions == sorted(positions)
        assert state["model_calls"] == 0


def test_a_second_replay_queues_nothing_and_writes_no_new_findings(morning):
    deps, _, _, _ = morning
    from app.storm_pipeline.tools import report

    before = {c: report.claim_view(c, db=deps.report_db)["findings"] for c in replay.FIRST_12}
    assert replay.queue_morning(deps) == []
    summary, _ = run(deps)
    assert summary["done"] == []
    after = {c: report.claim_view(c, db=deps.report_db)["findings"] for c in replay.FIRST_12}
    assert {c: len(v) for c, v in before.items()} == {c: len(v) for c, v in after.items()}


def test_the_live_drop_of_p25_runs_one_job_and_withdraws_the_too_dark_request(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    replay.queue_morning(deps)
    run(deps)
    count = len(job_rows(deps))
    job = replay.drop(deps)
    _, states = run(deps)
    assert len(job_rows(deps)) == count + 1
    steps = states[job]["steps_ran"]
    assert steps.index("photo_gate") < steps.index("photo_look:STORM-11-P25")
    assert [s for s in steps if s.startswith("photo_look")] == ["photo_look:STORM-11-P25"]
    key = request_draft.item_key("a photo of the west wall siding in daylight")
    assert Store(deps.store_path).drafts("RB-7811")[key]["status"] == "withdrawn"


def test_the_output_holds_ids_nodes_counts_and_tokens_only(morning):
    deps, _, _, _ = morning
    lines = replay.summary_lines(deps)
    assert lines
    for line in lines:
        assert re.fullmatch(
            r"job +\d+ RB-78\d\d [a-z]+ +[a-z]+ +findings=\d+ calls=\d+"
            r" tokens=\d+ \| [a-z_ >x0-9]+",
            line,
        ), line


def test_a_drop_for_a_claim_that_isnt_loaded_is_refused(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    with pytest.raises(replay.NotLoaded, match="claim not loaded"):
        replay.drop(deps, "RB-9999:after-1")
    assert job_rows(deps) == []


def test_a_stopped_replay_picks_up_and_writes_nothing_twice(tmp_path, masked12):
    stopped = []

    def fault(where):
        if where == "write_findings:3" and len(stopped) < 1:
            stopped.append(where)
            raise KeyboardInterrupt

    deps = make_deps(tmp_path, masked12, fault=fault)
    replay.queue_morning(deps)
    with pytest.raises(KeyboardInterrupt):
        run(deps)
    summary, _ = run(deps)
    assert not summary["failed"]
    from app.storm_pipeline.tools import report

    for claim in replay.FIRST_12:
        view = report.claim_view(claim, db=deps.report_db)["findings"]
        assert len(view) == len({f["id"] for f in view})
