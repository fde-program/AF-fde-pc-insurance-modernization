"""T27: the storm review graph, run by the client's JobRunner. Tests read steps_ran."""

from __future__ import annotations

import re
import sqlite3

from app.modernization.evidence_prompt import DECISION_WORDS
from app.storm_pipeline import events
from app.storm_pipeline.config import Deps
from app.storm_pipeline.graph import build
from app.storm_pipeline.state import by_id
from app.storm_pipeline.tools import report
from scripts import storm_graph
from tests.storm_support import (
    FIRST_12,
    FakeModel,
    copy_db,
    findings,
    job_rows,
    make_deps,
    nodes,
    queue_photo,
    queue_report,
    run,
)

FULL = [
    "load",
    "hold_check",
    "photo_gate",
    "reported_part",
    "photo_facts",
    "photo_look",
    "photo_look",
    "photo_look",
    "complete",
    "paper_checks",
    "history_checks",
    "instruction_check",
    "report_match",
    "limits",
    "request_draft",
    "write_findings",
    "send_request",  # T37: with no desk to record on, it sends nothing
]
CHECKS = ["photo_facts", "complete", "paper_checks", "history_checks", "instruction_check"]


def test_rb7801_photo_event_runs_every_step_in_order_with_the_model_off(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    queue_photo(deps, "RB-7801", "STORM-01-P01")
    summary, states = run(deps)
    assert summary["done"] == [1]
    steps = states[1]["steps_ran"]
    assert nodes(steps) == FULL
    assert sorted(s for s in steps if s.startswith("photo_look")) == [
        "photo_look:STORM-01-P01",
        "photo_look:STORM-01-P02",
        "photo_look:STORM-01-P03",
    ]
    assert states[1]["model_calls"] == 0


def test_a_late_paper_queues_a_check_and_finds_the_two_totals(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    first = events.enqueue_paper("RB-7833", "JVM-EV-262218", "2026-11-13", deps.report_db)
    again = events.enqueue_paper("RB-7833", "JVM-EV-262218", "2026-11-13", deps.report_db)
    assert first == 1 and again is None
    _, states = run(deps)
    assert len(states) == 1
    assert "paper_checks" in states[1]["steps_ran"]
    found = findings(deps, "RB-7833")
    assert "same-number-two-totals:INV-3105" in found
    assert "$1,240.00" in found["same-number-two-totals:INV-3105"]["text"]
    assert "$2,240.00" in found["same-number-two-totals:INV-3105"]["text"]


def test_a_paper_not_arrived_yet_is_not_on_file(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    events.enqueue_paper("RB-7833", "JVM-EV-262118", "2026-11-06", deps.report_db)
    _, states = run(deps)
    assert [p["document_id"] for p in states[1]["papers"]] == ["JVM-EV-262118"]
    assert "same-number-two-totals:INV-3105" not in findings(deps, "RB-7833")


def test_a_claim_with_no_photos_runs_every_check_and_no_photo_look(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7814", "2026-10-30")
    _, states = run(deps)
    steps = nodes(states[1]["steps_ran"])
    assert "photo_look" not in steps
    assert steps == [s for s in FULL if s != "photo_look"]


def test_the_same_photo_event_twice_is_one_job_and_one_copy_of_each_finding(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    assert queue_photo(deps, "RB-7801", "STORM-01-P01") == 1
    assert queue_photo(deps, "RB-7801", "STORM-01-P01") is None
    _, states = run(deps)
    assert len(job_rows(deps)) == 1
    view = report.claim_view("RB-7801", db=deps.report_db)["findings"]
    assert len(view) == len({f["id"] for f in view})


def test_a_return_job_runs_only_the_named_step(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    events.enqueue_paper("RB-7833", "JVM-EV-262218", "2026-11-13", deps.report_db)
    run(deps)
    sent = report.reject(
        "RB-7833",
        "same-number-two-totals:INV-3105",
        "Glazier confirmed by phone",
        db=deps.report_db,
    )
    assert sent["status"] == "returned"
    _, states = run(deps)
    steps = states[sent["job_id"]]["steps_ran"]
    assert steps == ["load", "hold_check", "paper_checks", "write_findings", "send_request"]
    assert not set(CHECKS) - {"paper_checks"} & set(steps)
    assert findings(deps, "RB-7833")["same-number-two-totals:INV-3105"]["status"] == "pending"


def test_a_return_to_a_step_that_cant_rework_stays_with_the_adjuster(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    queue_photo(deps, "RB-7801", "STORM-01-P01")
    run(deps)
    sent = report.reject("RB-7801", "photo-look:STORM-01-P02", "Look again", db=deps.report_db)
    _, states = run(deps)
    steps = states[sent["job_id"]]["steps_ran"]
    assert steps == [
        "load",
        "hold_check",
        "needs_person",
        "request_draft",
        "write_findings",
        "send_request",
    ]


def _conditional_edges() -> set[tuple[str, str]]:
    graph = build(None, Deps()).get_graph()
    return {(e.source, e.target) for e in graph.edges if e.conditional}


def test_every_conditional_edge_is_in_the_printed_diagram():
    drawing = storm_graph.TARGET.read_text(encoding="utf-8")
    drawn = set(re.findall(r"^\s*(\w+) -\.-> (\w+);", drawing, re.MULTILINE))
    assert _conditional_edges() == drawn
    assert drawing == storm_graph.render(), "run: uv run python -m scripts.storm_graph"


def test_decided_and_held_are_edges_not_nodes():
    graph = build(None, Deps()).get_graph()
    assert not {"decided", "end_decided", "end_held", "held"} & set(graph.nodes)
    assert ("load", "__end__") in _conditional_edges()
    assert ("hold_check", "__end__") in _conditional_edges()


def test_reducer_keeps_both_steps_and_a_rerun_replaces_by_id(tmp_path, masked12):
    assert by_id([{"id": "a", "t": 1}], [{"id": "b", "t": 2}]) == [
        {"id": "a", "t": 1},
        {"id": "b", "t": 2},
    ]
    assert by_id([{"id": "a", "t": 1}], [{"id": "a", "t": 9}]) == [{"id": "a", "t": 9}]
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7801", "2026-10-30")
    _, states = run(deps)
    steps = {f["step"] for f in states[1]["findings"]}
    assert {"photo_facts", "complete", "photo_look"} <= steps


def test_a_decided_claim_stops_after_load(tmp_path, masked12, desk_db):
    db = copy_db(desk_db, tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE claims SET status = 'DENIED' WHERE id = (SELECT claim_id FROM"
            " fnol_submissions WHERE submission_id = 'RB-7801')"
        )
    deps = make_deps(tmp_path, masked12, app_db=db)
    queue_photo(deps, "RB-7801", "STORM-01-P01")
    _, states = run(deps)
    assert states[1]["steps_ran"] == ["load"]
    assert states[1]["note"] == "decided, nothing to check"
    assert findings(deps, "RB-7801") == {}


def test_a_write_crash_after_two_findings_writes_each_once_on_retry(tmp_path, masked12):
    crashed = []

    def fault(where):
        if where == "write_findings:2" and not crashed:
            crashed.append(where)
            raise RuntimeError("crash on purpose after two writes")

    deps = make_deps(tmp_path, masked12, fault=fault)
    queue_photo(deps, "RB-7801", "STORM-01-P01")
    summary, states = run(deps)
    assert crashed and summary["done"] == [1] and summary["retry"] == [1]
    view = report.claim_view("RB-7801", db=deps.report_db)["findings"]
    expected = {f["id"] for f in states[1]["findings"]} | {d["id"] for d in states[1]["drafts"]}
    assert len(view) == len(expected) == len({f["id"] for f in view})


def test_three_failures_mark_the_job_failed_and_say_so_on_the_page(tmp_path, masked12):
    def fault(where):
        if where == "complete":
            raise RuntimeError("broken on purpose")

    deps = make_deps(tmp_path, masked12, fault=fault)
    queue_photo(deps, "RB-7801", "STORM-01-P01")
    summary, _ = run(deps)
    assert summary["failed"] == [1]
    assert "broken on purpose" in job_rows(deps)[0]["last_error"]
    page = findings(deps, "RB-7801")
    assert page["background-check-failed"]["text"] == (
        "The background check couldn't finish; look at it by hand."
    )


def test_no_finding_on_the_first_12_has_decision_words_or_the_word_fraud(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    for claim in FIRST_12:
        queue_report(deps, claim, "2027-01-31")
    summary, _ = run(deps)
    assert not summary["failed"]
    for claim in FIRST_12:
        for f in findings(deps, claim).values():
            assert not DECISION_WORDS.search(f["text"]), f["text"]
            assert "fraud" not in f["text"].lower(), f["text"]
