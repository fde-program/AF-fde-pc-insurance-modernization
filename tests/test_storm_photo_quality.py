"""T30 (Frank, 28 Dec): photo quality judged by code on the masked copy; the rest to a person."""

from __future__ import annotations

import hashlib
import io
import json

import pytest
from PIL import Image, ImageFilter

from app.storm_pipeline import photo_quality, photos, send_request
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import storage
from tests.storm_support import FakeModel, findings, make_deps, nodes, queue_report, run

KNOWN = json.loads(open("tests/fixtures/storm/known_answers.json").read())
KNOWN_PHOTOS = sorted(p for p in KNOWN if not p.startswith("_"))
PASSED_LINE = f"went to a person: {photo_quality.PASSED}"


def _masked(masked12, pid) -> bytes:
    return photos.load_for_model(pid, masked12[0]).data


def _jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG")
    return out.getvalue()


@pytest.mark.parametrize("pid", KNOWN_PHOTOS)
def test_the_cutoffs_on_the_known_answers(masked12, pid):
    failed = photo_quality.check(_masked(masked12, pid))
    if KNOWN[pid].get("view") == "too_dark_or_blurred":
        assert failed and failed.code == "too_dark"  # RB-7811's P24
    else:
        assert failed is None, (pid, photo_quality.measure(_masked(masked12, pid)))


def test_every_masked_fixture_photo_only_p24_is_caught(masked12):
    listed = storage.load_agent_inputs(masked12[0])
    caught = {
        pid: failed.code
        for pid in listed
        if (failed := photo_quality.check(_masked(masked12, pid)))
    }
    assert caught == {"STORM-11-P24": "too_dark"}


def test_blurry_and_too_small_are_caught_by_code(masked12):
    with Image.open(io.BytesIO(_masked(masked12, "STORM-11-P25"))) as clear:
        blurred = _jpeg(clear.filter(ImageFilter.GaussianBlur(6)))
        small = _jpeg(clear.resize((200, 140)))
    assert photo_quality.check(blurred).reason == "photo too blurry to see the damage"
    assert photo_quality.check(small).reason == "photo too small to see the damage"


def test_rb7811s_dark_photo_is_judged_by_code_and_asks_for_a_daylight_photo(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    assert model.calls == []
    page = findings(deps, "RB-7811")
    assert page["photo-route:STORM-11-P24"]["text"] == (
        "STORM-11-P24 judged by code: photo too dark to see the damage."
    )
    assert states[1]["missing"][0] == "a photo of the west wall siding in daylight"


def test_a_photo_that_passes_goes_to_a_person_never_trusted(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]), trust_file=tmp_path / "no")
    queue_report(deps, "RB-7802")
    run(deps)
    line = findings(deps, "RB-7802")["photo-route:STORM-02-P04"]["text"]
    assert line == f"STORM-02-P04 {PASSED_LINE}."
    assert "judged by the model" not in line


def test_with_checked_labels_the_model_judges_and_it_says_so(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))  # every label trusted
    queue_report(deps, "RB-7802")
    run(deps)
    line = findings(deps, "RB-7802")["photo-route:STORM-02-P04"]["text"]
    assert line.startswith("STORM-02-P04 judged by the model")


def test_the_no_model_path_still_judges_quality_by_code(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)  # no model at all
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    page = findings(deps, "RB-7811")
    assert page["photo-route:STORM-11-P24"]["text"].startswith("STORM-11-P24 judged by code")
    assert "photo_facts" in states[1]["steps_ran"]


def test_a_blurry_photo_asks_for_a_clearer_one_through_the_template(
    tmp_path, masked12, monkeypatch
):
    real = photo_quality.check

    def blurry_p24(data):
        found = real(data)
        return photo_quality.Failed("blurry", photo_quality.REASONS["blurry"]) if found else None

    monkeypatch.setattr(photo_quality, "check", blurry_p24)
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    item = states[1]["missing"][0]
    assert item == "a clearer photo of the west wall siding"
    tid, _ = send_request.sendable_text("RB-7811", item)
    assert tid == "clearer-photo"


def test_the_same_picture_twice_on_a_claim_is_judged_by_code(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    Store(deps.store_path).add_evidence("RB-7805", "photo", "STORM-09-P20")
    queue_report(deps, "RB-7805")
    _, states = run(deps)
    page = findings(deps, "RB-7805")
    assert page["photo-route:STORM-09-P20"]["text"] == (
        "STORM-09-P20 judged by code: the same picture as STORM-05-P10 on this claim."
    )
    shared = storage.load_agent_inputs(masked12[0])["STORM-05-P10"]
    assert len([c for c in model.calls if hashlib.sha256(c["image"]).hexdigest() == shared]) == 1
    assert nodes(states[1]["steps_ran"]).count("photo_look") >= 1


def test_only_the_masked_copy_is_read_for_the_checks(tmp_path, masked12, monkeypatch):
    read = []
    real = photos.load_for_model

    def spy(pid, masked_dir, *a, **k):
        read.append(masked_dir)
        return real(pid, masked_dir, *a, **k)

    monkeypatch.setattr(photos, "load_for_model", spy)
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7811")
    run(deps)
    assert read and set(read) == {masked12[0]}


def test_the_replay_lists_each_photo_plainly(tmp_path, masked12):
    from app.storm_pipeline import replay

    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7811")
    queue_report(deps, "RB-7802")
    run(deps)
    lines = replay.photo_lines(deps)
    assert "RB-7811 STORM-11-P24 judged by code: photo too dark to see the damage" in lines
    assert f"RB-7802 STORM-02-P04 {PASSED_LINE}" in lines
