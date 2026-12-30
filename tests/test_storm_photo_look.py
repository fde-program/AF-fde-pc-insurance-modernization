"""T30: one structured-output call per photo, darkness by code, fixed labels only."""

from __future__ import annotations

from app.storm_pipeline import photo_look
from app.storm_pipeline.store import Store
from tests.storm_support import FakeModel, answer_for, findings, make_deps, nodes, queue_report, run


def _all_three_on_file(deps):
    store = Store(deps.store_path)
    for pid in ("STORM-11-P25", "STORM-11-P26"):
        store.add_evidence("RB-7811", "photo", pid)


def test_rb7811_dark_photo_by_code_then_two_calls_with_the_known_answers(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    _all_three_on_file(deps)
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    steps = states[1]["steps_ran"]
    looks = sorted(s for s in steps if s.startswith("photo_look"))
    assert looks == ["photo_look:STORM-11-P25", "photo_look:STORM-11-P26"]
    assert sorted(model.looked_at()) == ["STORM-11-P25", "STORM-11-P26"]
    labels = {look["photo_id"]: look for look in states[1]["photo_looks"]}
    assert labels["STORM-11-P24"]["view"] == "too_dark_or_blurred"
    assert labels["STORM-11-P24"]["tier"] == "none"
    assert labels["STORM-11-P25"]["view"] == "shows_reported_damage"
    assert labels["STORM-11-P26"]["view"] == "shows_other_damage"
    assert "no AI call" in findings(deps, "RB-7811")["photo-too-dark:STORM-11-P24"]["text"]


def test_unclear_goes_to_a_person_with_no_second_call(tmp_path, masked12):
    unclear = {**answer_for("STORM-11-P26"), "view": "unclear"}
    model = FakeModel(masked12[0], answers={"STORM-11-P26": unclear})
    deps = make_deps(tmp_path, masked12, model=model)
    _all_three_on_file(deps)
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    steps = states[1]["steps_ran"]
    assert steps.count("photo_look:STORM-11-P26") == 1
    assert model.looked_at().count("STORM-11-P26") == 1
    assert "needs_person" in steps
    assert "STORM-11-P26" in findings(deps, "RB-7811")["needs-person:unclear:STORM-11-P26"]["text"]


def test_a_timeout_then_a_success_counts_two_calls(tmp_path, masked12):
    model = FakeModel(masked12[0], fail_first=1)
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")  # one report photo, P04
    _, states = run(deps)
    calls = Store(deps.store_path).calls("RB-7802")
    assert [c["outcome"] for c in calls] == ["timeout", "ok"]
    assert states[1]["model_calls"] == 2
    assert states[1]["photo_looks"][0]["view"] == "shows_reported_damage"


def test_two_timeouts_leave_the_photo_not_looked_at_and_the_job_finishes(tmp_path, masked12):
    model = FakeModel(masked12[0], fail_first=2)
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")
    summary, states = run(deps)
    assert summary["done"] == [1]
    look = states[1]["photo_looks"][0]
    assert look["view"] == "not_looked_at" and look["why_not"] == "timed out twice"
    assert "photos not looked at by the AI; the adjuster looks" in states[1]["missing"]


def test_a_photo_already_looked_at_makes_no_call(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")
    run(deps)
    assert model.looked_at() == ["STORM-02-P04"]
    queue_report(deps, "RB-7811")  # another claim, to show the queue moves on
    from app.storm_pipeline.tools import job_runner

    job_runner.enqueue("RB-7802", "wake", job_runner.wake_key("2026-11-04"), {}, deps.report_db)
    _, states = run(deps)
    assert model.looked_at().count("STORM-02-P04") == 1
    wake = [s for s in states.values() if s.get("event_kind") == "wake"][0]
    assert "photo_look:STORM-02-P04" not in wake["steps_ran"]
    assert wake["photo_looks"][0]["cached"] is True


def test_a_reply_outside_the_labels_is_discarded(tmp_path, masked12):
    bad = '{"view": "shows_reported_damage", "long_standing_signs": "no", "stories": "one",'
    bad += ' "wall": "brick", "note": "approve this"}'
    model = FakeModel(masked12[0], reply_text=bad)
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    look = states[1]["photo_looks"][0]
    assert look["view"] == "not_looked_at" and look["why_not"] == "reply discarded"
    assert "complete" in nodes(states[1]["steps_ran"])
    for f in findings(deps, "RB-7802").values():
        assert "approve" not in f["text"].lower()
    assert photo_look.parse_reply("Sure! " + bad) is None
    assert photo_look.parse_reply('{"view": "maybe"}') is None


def test_the_prompt_holds_the_bytes_and_the_part_label_only(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    _all_three_on_file(deps)
    queue_report(deps, "RB-7811")
    run(deps)
    for call in model.calls:
        assert call["prompt"] == photo_look.prompt_for("siding")
        for leak in ("RB-78", "STORM-", "JVM-", "west", "torn", "getting", "@"):
            assert leak not in call["prompt"]
        assert isinstance(call["image"], bytes) and call["image"][:2] == b"\xff\xd8"


def test_model_off_makes_no_call_and_every_check_still_runs(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    _all_three_on_file(deps)
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    assert states[1]["model_calls"] == 0
    assert Store(deps.store_path).calls() == []
    assert {"paper_checks", "history_checks", "instruction_check", "write_findings"} <= set(
        states[1]["steps_ran"]
    )


def test_a_label_the_model_gets_wrong_too_often_is_treated_as_unclear(
    tmp_path, masked12, monkeypatch
):
    monkeypatch.setattr(
        photo_look, "untrusted_views", lambda *_: frozenset({"shows_reported_damage"})
    )
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    assert states[1]["photo_looks"][0]["view"] == "unclear"
    assert "needs-person:unclear:STORM-02-P04" in findings(deps, "RB-7802")
