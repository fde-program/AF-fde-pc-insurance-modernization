"""T29: what's missing, most important first, and a draft asking for it (never sent)."""

from __future__ import annotations

import json

import pytest

from app.storm_pipeline import facts, parts, request_draft
from app.storm_pipeline.store import Store
from tests.storm_support import (
    SET,
    FakeModel,
    findings,
    make_deps,
    nodes,
    queue_reply,
    queue_report,
    run,
)

DAYLIGHT = "a photo of the west wall siding in daylight"
NOT_LOOKED = "photos not looked at by the AI; the adjuster looks"


def test_rb7811_with_only_the_dark_photo_asks_for_the_siding_in_daylight_first(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    state = states[1]
    assert state["missing"][0] == DAYLIGHT
    steps = nodes(state["steps_ran"])
    assert steps.index("reported_part") < steps.index("complete") < steps.index("request_draft")
    assert [d["item"] for d in state["drafts"] if d["status"] == "draft"] == [DAYLIGHT]
    assert "not sent" in findings(deps, "RB-7811")[state["drafts"][0]["id"]]["text"]


def test_after_p25_arrives_the_siding_photo_is_no_longer_missing_and_the_draft_is_withdrawn(
    tmp_path, masked12
):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7811")
    run(deps)
    queue_reply(deps, "RB-7811", 1)
    _, states = run(deps)
    reply = states[2]
    steps = reply["steps_ran"]
    assert "photo_look:STORM-11-P25" in steps
    assert steps.index("photo_look:STORM-11-P25") < steps.index("complete")
    assert steps.index("complete") < steps.index("request_draft")
    assert DAYLIGHT not in reply["missing"]
    key = request_draft.item_key(DAYLIGHT)
    assert Store(deps.store_path).drafts("RB-7811")[key]["status"] == "withdrawn"
    assert "withdrawn" in findings(deps, "RB-7811")[f"draft:{key}"]["text"]


def test_rb7802_has_nothing_missing_and_no_draft(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7802", "2026-11-30")
    _, states = run(deps)
    state = states[1]
    assert {"complete", "request_draft"} <= set(state["steps_ran"])
    assert state["missing"] == []
    assert state["drafts"] == []
    assert findings(deps, "RB-7802")["file-check"]["text"].startswith("Nothing is missing")


EXPECTED_GROUPS = {
    "Primary dwelling roof": "roof",
    "Rear porch roof": "roof",
    "Rear fence line": "fence",
    "East fence line": "fence",
    "West fence line": "fence",
    "Front fence line": "fence",
    "Front elevation": "outside wall",
    "Rear elevation": "outside wall",
    "East elevation": "outside wall",
    "West elevation": "outside wall",
    "North elevation": "outside wall",
    "South elevation": "outside wall",
    "Attached garage": "garage",
    "Detached shed": "outbuilding",
    "Detached workshop": "outbuilding",
    "Detached garage": "outbuilding",
    "Detached carport": "outbuilding",
    "Upper hall skylight": "skylight",
    "Stairwell skylight": "skylight",
    "Kitchen": "inside room",
    "Back bedroom": "inside room",
    "Basement": "inside room",
    "Bathroom": "inside room",
    "Den": "inside room",
    "Dining room": "inside room",
    "Family room": "inside room",
    "Ground floor": "inside room",
    "Laundry room": "inside room",
    "Upstairs hall": "inside room",
}


def test_every_location_in_the_100_reports_maps_to_its_group():
    reports = facts.storm_files(SET)["reports"].values()
    seen = {r["lossLoc"] for r in reports}
    assert len(seen) == 29 and seen == set(EXPECTED_GROUPS)
    for location, group in EXPECTED_GROUPS.items():
        assert parts.location_group(location) == group, location
    for r in reports:
        assert parts.reported_part(r["lossLoc"], r["lossDesc"]) != "other", r["submissionId"]


@pytest.mark.parametrize(
    ("claim", "part"),
    [
        ("RB-7807", "window"),
        ("RB-7811", "siding"),
        ("RB-7808", "gutters"),
        ("RB-7809", "garage door"),
        ("RB-7812", "roof"),
        ("RB-7804", "inside room"),
        ("RB-7805", "carport"),
    ],
)
def test_parts_from_the_table(claim, part):
    r = facts.storm_files(SET)["reports"][claim]
    assert parts.reported_part(r["lossLoc"], r["lossDesc"]) == part


def test_a_free_text_location_is_matched_on_its_first_words_or_not_compared():
    assert parts.location_group("Kitchen at insured property") == "inside room"
    assert parts.location_group("Laundry room wall cavity") == "inside room"
    assert parts.location_group("Stonebridge Avenue and 4th Street") == "other"
    assert not parts.same_group("other", "other")


def test_the_draft_step_sees_only_the_submission_id_and_the_missing_items(
    tmp_path, masked12, monkeypatch
):
    seen = []
    real = request_draft.drafts_for

    def spy(store, view):
        seen.append(dict(view))
        return real(store, view)

    monkeypatch.setattr(request_draft, "drafts_for", spy)
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7812")  # a claim with flags, a past claim and masked photos
    run(deps)
    assert seen and all(set(v) == {"submission_id", "missing"} for v in seen)


def test_the_no_model_path_says_not_looked_at_instead_of_guessing(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7811")
    queue_reply(deps, "RB-7811", 1)
    _, states = run(deps)
    reply = states[2]
    assert reply["missing"][0] == NOT_LOOKED
    assert DAYLIGHT not in reply["missing"]
    assert "photo_look:STORM-11-P25" in reply["steps_ran"]
    assert reply["model_calls"] == 0


def test_an_unknown_location_is_other_and_goes_to_a_person(tmp_path, masked12, monkeypatch):
    real = facts.report_for

    def pool_house(files, sub):
        row = real(files, sub)
        return {**row, "lossLoc": "Pool house"} if sub == "RB-7814" else row

    monkeypatch.setattr(facts, "report_for", pool_house)
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7814")
    _, states = run(deps)
    state = states[1]
    assert state["reported_part"] == "other"
    steps = state["steps_ran"]
    assert steps.index("reported_part") < steps.index("limits") < steps.index("needs_person")
    assert not any(m.startswith("a photo") for m in state["missing"])
    page = findings(deps, "RB-7814")
    assert page["needs-person:part"]["text"] == "Part not recognised; check by hand."


def test_the_draft_template_has_no_decision_words():
    from app.modernization.evidence_prompt import DECISION_WORDS

    text = request_draft.TEMPLATE.format(submission_id="RB-7811", item=DAYLIGHT)
    assert not DECISION_WORDS.search(text)
    assert json.dumps(text)
