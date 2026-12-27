"""T32: a reply mid-check keeps the work done; a crash repeats nothing."""

from __future__ import annotations

import io

from PIL import Image, ImageStat

from app.storm_pipeline import request_draft
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import job_runner, report
from tests.storm_support import (
    FakeModel,
    findings,
    job_rows,
    make_deps,
    nodes,
    queue_reply,
    queue_report,
    run,
)

DAYLIGHT = "a photo of the west wall siding in daylight"


def test_a_reply_during_the_first_job_runs_after_it_and_looks_at_p25_only(tmp_path, masked12):
    model = FakeModel(masked12[0])
    queued = []

    def fault(where):
        if where == "complete" and not queued:  # the reply lands while job 1 is mid-check
            queued.append(queue_reply(deps, "RB-7811", 1))

    deps = make_deps(tmp_path, masked12, model=model, fault=fault)
    queue_report(deps, "RB-7811")
    summary, states = run(deps)
    assert queued == [2] and summary["done"] == [1, 2]
    first, reply = states[1], states[2]
    assert nodes(first["steps_ran"])[-1] == "write_findings"
    assert first["missing"][0] == DAYLIGHT
    assert reply["steps_ran"][:2] == ["load", "hold_check"]
    assert [s for s in reply["steps_ran"] if s.startswith("photo_look")] == [
        "photo_look:STORM-11-P25"
    ]
    assert model.looked_at() == ["STORM-11-P25"]
    assert first["evidence_version"] != reply["evidence_version"]
    key = request_draft.item_key(DAYLIGHT)
    assert Store(deps.store_path).drafts("RB-7811")[key]["status"] == "withdrawn"


def test_the_same_reply_twice_is_one_job_on_one_thread(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    assert queue_reply(deps, "RB-7811", 1) == 1
    assert queue_reply(deps, "RB-7811", 1) is None
    _, states = run(deps)
    assert len(job_rows(deps)) == 1 and list(states) == [1]


def test_a_crash_after_the_photo_look_repeats_no_call_and_counts_spend_once(tmp_path, masked12):
    model = FakeModel(masked12[0])
    crashed = []

    def fault(where):
        if where == "complete" and not crashed:
            crashed.append(where)
            raise RuntimeError("process died after photo_look, before write")

    deps = make_deps(tmp_path, masked12, model=model, fault=fault)
    queue_report(deps, "RB-7802")
    summary, states = run(deps)
    assert crashed and summary["retry"] == [1] and summary["done"] == [1]
    assert model.looked_at() == ["STORM-02-P04"]
    assert states[1]["steps_ran"].count("write_findings") == 1
    assert len(Store(deps.store_path).calls("RB-7802")) == 1
    spend = job_runner.claim_spend("RB-7802", db=deps.report_db)
    assert spend["calls"] == 1 and spend["tokens"] == 1900
    view = report.claim_view("RB-7802", db=deps.report_db)["findings"]
    assert len(view) == len({f["id"] for f in view})


def test_p05_dropped_in_live_is_looked_at_only_as_the_masked_copy_with_the_plate_black(
    tmp_path, masked12
):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")
    run(deps)
    queue_reply(deps, "RB-7802", 1)
    _, states = run(deps)
    steps = states[2]["steps_ran"]
    assert steps.index("photo_gate") < steps.index("photo_look:STORM-02-P05")
    sent = next(c for c in model.calls if c["photo_id"] == "STORM-02-P05")
    with Image.open(io.BytesIO(sent["image"])) as image:
        plate = image.convert("L").crop((368, 521, 544, 628))
        assert ImageStat.Stat(plate).mean[0] < 8


def test_a_text_only_reply_reruns_the_code_checks_with_no_call(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7801")
    run(deps)
    calls = len(model.calls)
    queue_reply(deps, "RB-7801", 1)
    _, states = run(deps)
    reply = states[2]
    assert len(model.calls) == calls
    assert reply["model_calls"] == 0
    assert {"paper_checks", "history_checks", "instruction_check"} <= set(reply["steps_ran"])
    timeline = report.claim_view("RB-7801", db=deps.report_db)["timeline"]
    assert any("When does the money come?" in line["text"] for line in timeline)
    assert "When does the money come?" not in str(reply)  # the text never enters the state
    assert findings(deps, "RB-7801")
