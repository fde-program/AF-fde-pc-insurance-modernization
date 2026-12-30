"""T33's "model off for every claim" switch covers the two assistants, the worry step and the
question box (Codex, final review of #94). Fake models only; no test makes a network call."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.auth import COOKIE_NAME, csrf_token
from app.storm_pipeline import assistants_graph, events, holds
from app.storm_pipeline import question_box as box
from app.storm_pipeline.assistant_loop import MODEL_OFF, SWITCHED_OFF, SavedAnswers
from app.storm_pipeline.assistants_graph import run_claim
from app.storm_pipeline.store import Store
from tests.storm_support import make_deps, queue_report, run
from tests.test_storm_assistants_graph import PoliteModel, deps


def _off(store_path):
    Store(store_path).log_switch("model_off", "theo.martin")


def test_switched_off_neither_assistant_nor_the_worry_step_calls_the_model(addon_db, tmp_path):
    model = PoliteModel()
    d = deps(addon_db, tmp_path, model)
    _off(d.store_path)
    state = run_claim(d, "RB-7909")
    assert not model.systems  # no call from either assistant or the worry step
    assert Store(d.store_path).calls("RB-7909") == []
    assert MODEL_OFF in state["file_result"]["why"]
    assert state["file_result"]["outcome"] == "to_adjuster"
    assert state["review_note"]["stopped"] == MODEL_OFF
    assert state["steps_ran"][-1] == "adjuster_page"  # the file still reaches the adjuster


def test_switched_back_on_both_assistants_run_again(addon_db, tmp_path):
    model = PoliteModel()
    d = deps(addon_db, tmp_path, model)
    _off(d.store_path)
    Store(d.store_path).log_switch("model_on", "theo.martin")
    state = run_claim(d, "RB-7909")
    assert {"file_assistant", "review_assistant"} <= set(state["steps_ran"])
    steps = {c["step"] for c in Store(d.store_path).calls("RB-7909")}
    assert steps == {"file_assistant", "review_assistant"}


def test_a_switch_that_cant_be_read_counts_as_off(addon_db, tmp_path, monkeypatch):
    def broken(_store):
        raise OSError("store unreadable")

    monkeypatch.setattr(holds, "model_switched_off", broken)
    model = PoliteModel()
    state = run_claim(deps(addon_db, tmp_path, model), "RB-7909")
    assert not model.systems
    assert state["review_note"]["stopped"] == MODEL_OFF


def test_no_store_to_read_the_switch_from_counts_as_off():
    d = assistants_graph.AssistantDeps(app_db=None, model="m")
    assert assistants_graph.model_or_off(d, "m") is SWITCHED_OFF
    assert assistants_graph.model_or_off(d, None) is None


class CountingModel(SavedAnswers):
    calls: int = 0

    def turn(self, system, messages, tools):
        self.calls += 1
        return super().turn(system, messages, tools)


def test_switched_off_the_question_box_makes_no_call_and_says_the_ai_is_off(
    app, masked12, tmp_path
):
    storm = make_deps(tmp_path, masked12)
    events.enqueue_paper("RB-7833", "JVM-EV-262218", "2026-11-13", storm.report_db)
    queue_report(storm, "RB-7812", "2026-11-30")
    summary, _ = run(storm)
    assert not summary["failed"]
    app.state.storm_report_db = storm.report_db
    app.state.storm_store_path = storm.store_path
    model = CountingModel([[("past_claims", {})]])
    app.state.storm_question_model = model
    _off(storm.store_path)
    with TestClient(app) as client:
        client.cookies.set(COOKIE_NAME, "eli.brooks")
        token = csrf_token(app.state.settings.session_secret, "eli.brooks")
        reply = client.post(
            "/storm/claims/RB-7833/question", data={"question": "why flagged?", "csrf": token}
        ).json()
    assert reply["answer"] == box.AI_OFF and reply["available"] is False
    assert model.calls == 0
