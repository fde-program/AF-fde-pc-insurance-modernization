"""The add-on files' graph: fixed checks first, then the two assistants apart, then the page."""

from __future__ import annotations

import json

from app.storm_pipeline.assistant_loop import ToolCall, Turn
from app.storm_pipeline.assistants_graph import AssistantDeps, build, page_findings, run_claim
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import report


class PoliteModel:
    """Reads the file, then ends: finish for the file assistant, write_note for the review."""

    name = "claude-haiku-5-5"

    def __init__(self):
        self.systems: list[str] = []
        self.openings: list[str] = []

    def turn(self, system, messages, tools):
        names = {t["name"] for t in tools}
        if "list_worries" in names:  # the worry step reads only the finished note
            return Turn([ToolCall("w", "list_worries", {"worries": []})], 40, 10)
        if len(messages) == 1:
            self.systems.append(system)
            self.openings.append(messages[0]["content"])
            return Turn([ToolCall("a", "file_papers", {})], 50, 10)
        papers = json.loads(messages[-1]["content"][0]["content"])
        if "finish" in names:
            args = {"outcome": "to_adjuster", "why": "Read the papers; the adjuster looks."}
            return Turn([ToolCall("b", "finish", args)], 80, 20)
        point = {"text": "The papers on file agree.", "sources": [papers[0]["id"]]}
        return Turn([ToolCall("c", "write_note", {"flag": False, "points": [point]})], 80, 20)


def deps(addon_db, tmp_path, model=None):
    return AssistantDeps(
        app_db=addon_db,
        report_db=tmp_path / "storm.db",
        store_path=tmp_path / "pipeline.sqlite",
        model=model,
    )


def test_the_graph_has_the_two_assistants_apart():
    graph = build(AssistantDeps(app_db=None)).get_graph()
    edges = {(e.source, e.target) for e in graph.edges}
    assert ("file_assistant", "review_assistant") not in edges
    assert ("review_assistant", "file_assistant") not in edges
    assert {("fixed_checks", "file_assistant"), ("fixed_checks", "review_assistant")} <= edges


def test_a_file_on_hold_never_reaches_the_file_assistant(addon_db, tmp_path):
    model = PoliteModel()
    state = run_claim(deps(addon_db, tmp_path, model), "RB-7922")
    assert "file_assistant" not in state["steps_ran"]
    assert "review_assistant" in state["steps_ran"]
    assert state["review_note"]["flag"] is False
    page = report.claim_view("RB-7922", db=tmp_path / "storm.db")
    assert any("With the adjuster" in f["text"] for f in page["findings"])


def test_a_photo_waiting_is_settled_by_code_with_no_model_call(addon_db, tmp_path):
    model = PoliteModel()
    state = run_claim(deps(addon_db, tmp_path, model), "RB-7923")
    assert state["steps_ran"] == ["fixed_checks", "adjuster_page"]
    assert not model.systems
    assert Store(tmp_path / "pipeline.sqlite").calls("RB-7923") == []


def test_both_assistants_run_side_by_side_and_their_calls_are_recorded(addon_db, tmp_path):
    model = PoliteModel()
    state = run_claim(deps(addon_db, tmp_path, model), "RB-7909")
    assert {"file_assistant", "review_assistant"} <= set(state["steps_ran"])
    assert state["steps_ran"][-1] == "adjuster_page"
    assert state["steps_ran"].count("adjuster_page") == 1  # one page write, after both
    calls = Store(tmp_path / "pipeline.sqlite").calls("RB-7909")
    assert {c["step"] for c in calls} == {"file_assistant", "review_assistant"}
    assert all(c["tokens_in"] and c["model"] == "claude-haiku-5-5" for c in calls)


def test_what_each_assistant_is_told_holds_no_personal_details_or_folder_names(addon_db, tmp_path):
    model = PoliteModel()
    run_claim(deps(addon_db, tmp_path, model), "RB-7909")
    told = " ".join(model.systems + model.openings)
    assert "JVM-HO-" not in told and "possible" not in told.lower()
    assert "folder" not in told.lower()


def test_with_no_model_every_file_still_reaches_the_adjuster(addon_db, tmp_path):
    state = run_claim(deps(addon_db, tmp_path), "RB-7909")
    assert state["file_result"]["outcome"] == "to_adjuster"
    assert state["review_note"]["stopped"] == "no model"
    rows = page_findings(state)
    assert {r["id"] for r in rows} == {"file-assistant:RB-7909", "review-note:RB-7909"}


def test_the_page_says_how_many_asks_of_the_policyholder_are_left(addon_db, tmp_path):
    state = run_claim(deps(addon_db, tmp_path, PoliteModel()), "RB-7920")
    line = next(r for r in page_findings(state) if r["id"] == "file-assistant:RB-7920")
    assert "Asks of the policyholder left: 0 of 3." in line["text"]
