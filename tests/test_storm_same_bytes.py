"""Two photo ids with identical masked bytes on one claim: two results, one model call."""

from __future__ import annotations

import hashlib
import json

from app.storm_pipeline.store import Store
from tests.storm_support import FakeModel, findings, make_deps, queue_report, run


def _calls_on(model, sha):
    return [c for c in model.calls if hashlib.sha256(c["image"]).hexdigest() == sha]


def test_two_photos_with_identical_masked_bytes_get_two_results_and_one_call(tmp_path, masked12):
    listed = json.loads((masked12[0] / "agent_inputs.json").read_text())
    assert listed["STORM-05-P10"] == listed["STORM-09-P20"]  # the same file sent twice
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    Store(deps.store_path).add_evidence("RB-7805", "photo", "STORM-09-P20")
    queue_report(deps, "RB-7805")
    _, states = run(deps)
    looks = {look["photo_id"]: look for look in states[1]["photo_looks"]}
    assert {"STORM-05-P10", "STORM-09-P20"} <= set(looks)
    # Frank, 28 Dec: the repeat is judged by code ("the same picture as ...") with no call.
    assert looks["STORM-09-P20"]["why_not"] == "the same picture as STORM-05-P10 on this claim"
    assert len(_calls_on(model, listed["STORM-05-P10"])) == 1
    looked = [s for s in states[1]["steps_ran"] if s.startswith("photo_look:")]
    assert len([s for s in looked if s.endswith(("P10", "P20"))]) == 1
    page = findings(deps, "RB-7805")
    assert "photo-look:STORM-05-P10" in page and "photo-quality:STORM-09-P20" in page
