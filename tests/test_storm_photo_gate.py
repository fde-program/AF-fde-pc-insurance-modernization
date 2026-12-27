"""T28: only masked photos reach the model; originals stay with the adjuster."""

from __future__ import annotations

import io
import json
import shutil

import pytest
from PIL import Image, ImageStat

from app.storm_pipeline import photos
from app.storm_pipeline.runner import make_runner
from tests.storm_support import (
    SET,
    FakeModel,
    findings,
    make_deps,
    mask_into,
    nodes,
    queue_report,
    run,
)

P29_BOX = (230, 208, 407, 330)  # masks.json: the bank card


def _index(steps: list[str], name: str) -> int:
    return steps.index(name)


def test_p29_reaches_the_model_only_as_the_masked_copy_with_the_card_black(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7812")
    _, states = run(deps)
    steps = states[1]["steps_ran"]
    assert _index(steps, "photo_gate") < _index(steps, "photo_look:STORM-12-P29")
    listed = json.loads((masked12[0] / "agent_inputs.json").read_text())
    sent = next(c for c in model.calls if c["photo_id"] == "STORM-12-P29")
    import hashlib

    assert hashlib.sha256(sent["image"]).hexdigest() == listed["STORM-12-P29"]
    with Image.open(io.BytesIO(sent["image"])) as image:
        box = image.convert("L").crop(P29_BOX)
        assert ImageStat.Stat(box).mean[0] < 8  # black, give or take JPEG noise


def test_the_original_is_refused_and_no_call_is_made(tmp_path, masked12):
    model = FakeModel(masked12[0])
    with pytest.raises(photos.NotAllowedForAgent):
        photos.load_for_model(SET / "photos" / "STORM-12-P29.jpg", masked12[0])
    assert model.calls == []


def test_a_photo_with_no_mask_entry_skips_the_look_and_is_listed_for_a_person(tmp_path):
    masks = json.loads((SET / "photos" / "masks.json").read_text())
    del masks["STORM-12-P29"]
    masked = mask_into(tmp_path / "m", ["RB-7812"], masks)
    model = FakeModel(masked[0])
    deps = make_deps(tmp_path, masked, model=model)
    queue_report(deps, "RB-7812")
    _, states = run(deps)
    steps = states[1]["steps_ran"]
    assert "photo_gate" in steps
    assert "photo_look:STORM-12-P29" not in steps
    assert "STORM-12-P29" not in model.looked_at()
    page = findings(deps, "RB-7812")
    assert "not checked for private details" in page["photo-not-masked:STORM-12-P29"]["text"]
    assert "STORM-12-P29" in page["needs-person:not-masked"]["text"]


def _walk(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _walk(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _walk(v)
    else:
        yield value


def test_no_checkpoint_holds_an_original_path_or_photo_bytes(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7812")
    run(deps)
    runner = make_runner(deps)
    try:
        history = list(runner.app.get_state_history({"configurable": {"thread_id": "job-1"}}))
    finally:
        runner.close()
    assert history
    for snap in history:
        for value in _walk(snap.values):
            assert not isinstance(value, bytes)
            assert "claims_set/photos" not in str(value)
            assert "masked/" not in str(value)


def test_a_masked_copy_changed_after_masking_is_refused(tmp_path, masked12):
    copy = tmp_path / "masked"
    shutil.copytree(masked12[0], copy)
    target = copy / "STORM-12-P29.jpg"
    data = bytearray(target.read_bytes())
    data[-10] ^= 0xFF
    target.write_bytes(bytes(data))
    model = FakeModel(copy)
    deps = make_deps(tmp_path, (copy, masked12[1]), model=model)
    queue_report(deps, "RB-7812")
    _, states = run(deps)
    assert "photo_look:STORM-12-P29" not in states[1]["steps_ran"]
    assert "STORM-12-P29" not in model.looked_at()
    assert "photo-not-masked:STORM-12-P29" in findings(deps, "RB-7812")


def test_no_masked_folder_means_code_only_checks(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, (tmp_path / "never-masked", masked12[1]), model=model)
    queue_report(deps, "RB-7812")
    _, states = run(deps)
    steps = nodes(states[1]["steps_ran"])
    assert "photo_look" not in steps
    assert {"photo_facts", "paper_checks", "history_checks", "write_findings"} <= set(steps)
    assert model.calls == []
    assert "weren't masked yet" in findings(deps, "RB-7812")["photos-not-masked"]["text"]
