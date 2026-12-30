"""Week 4 "Done when" boxes closed by test: T27, T29, T30, T32, T36 and T38."""

from __future__ import annotations

import json
import re

import pytest
from fastapi.testclient import TestClient

from app.config import FIXTURES_DIR, Settings
from app.main import create_app
from app.seed import seed_database
from app.storm_pipeline import complete, replay
from app.storm_pipeline.tools import job_runner
from tests.storm_support import (
    FakeModel,
    job_rows,
    make_deps,
    nodes,
    queue_photo,
    queue_reply,
    queue_report,
    run,
)

CHECKS = ["complete", "paper_checks", "history_checks", "instruction_check", "report_match"]
FULL_ROUTE = ["load", "hold_check", "photo_gate", "reported_part", "photo_facts"]
DAYLIGHT = "a photo of the west wall siding in daylight"


# --------------------------------------------------------------------------- T29 repair paper


def _state(*paper_kinds: str) -> dict:
    """A file whose only open question is the repair paper (no reported part, no photos)."""
    return {
        "reported_part": "other",
        "photos": [],
        "photo_looks": [],
        "papers": [{"kind": kind} for kind in paper_kinds],
    }


def test_t29_an_estimate_and_no_invoice_means_no_paper_is_missing():
    assert complete.missing_items(_state("estimate", "customer_reply")) == []
    items, found = complete.check(_state("estimate"))
    assert items == [] and found[0]["text"].startswith("Nothing is missing")


def test_t29_an_invoice_and_no_estimate_means_no_paper_is_missing():
    assert complete.missing_items(_state("invoice")) == []
    assert complete.missing_items(_state("customer_reply", "invoice")) == []


def test_t29_neither_paper_lists_one_item_not_two():
    for kinds in ((), ("customer_reply",), ("photo_receipt",)):
        items = complete.missing_items(_state(*kinds))
        assert items == [complete.PAPER_ITEM], kinds
    assert "estimate" in complete.PAPER_ITEM and "invoice" in complete.PAPER_ITEM
    text = complete.check(_state())[1][0]["text"]
    assert text.count("1)") == 1 and "2)" not in text


# --------------------------------------------------------------------------- T27 RB-7808 wake-up


def test_t27_rb7808_wake_up_with_nothing_new_runs_the_checks_and_makes_no_model_call(
    tmp_path, masked12
):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7808")
    _, states = run(deps)
    assert sorted(model.looked_at()) == ["STORM-08-P17", "STORM-08-P18"]  # the model was on
    calls_before = len(model.calls)

    wake = job_runner.enqueue_wake("RB-7808", "2026-11-06", db=deps.report_db)
    assert wake is not None
    assert job_runner.enqueue_wake("RB-7808", "2026-11-06", db=deps.report_db) is None
    _, states = run(deps)
    woke = states[wake]
    assert woke["event_kind"] == "wake"
    assert len(model.calls) == calls_before  # counted on the stand-in: no new call
    assert woke["model_calls"] == 0
    steps = nodes(woke["steps_ran"])
    assert "photo_look" not in steps
    assert steps[: len(FULL_ROUTE)] == FULL_ROUTE
    positions = [steps.index(s) for s in CHECKS]
    assert positions == sorted(positions)
    assert woke["evidence_version"] == states[1]["evidence_version"]  # nothing new
    assert all(look["cached"] for look in woke["photo_looks"])
    assert [r["event_kind"] for r in job_rows(deps)].count("wake") == 1  # one a day only


# --------------------------------------------------------------------------- T30 cache on reply


def test_t30_rb7811_reply_job_makes_no_call_for_p25_already_looked_at(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7811")
    run(deps)
    photo_job = queue_photo(deps, "RB-7811", "STORM-11-P25")
    run(deps)
    assert model.looked_at() == ["STORM-11-P25"]  # P25 looked at once, by its photo event

    reply = queue_reply(deps, "RB-7811", 1)  # the reply that carries P25
    _, states = run(deps)
    assert reply > photo_job
    assert model.looked_at() == ["STORM-11-P25"]  # still one call: the reply job made none
    job = states[reply]
    assert job["event_kind"] == "reply"
    assert not [s for s in job["steps_ran"] if s.startswith("photo_look")]
    looks = {look["photo_id"]: look for look in job["photo_looks"]}
    assert looks["STORM-11-P25"]["cached"] is True
    assert looks["STORM-11-P25"]["view"] == "shows_reported_damage"
    assert DAYLIGHT not in job["missing"]


# --------------------------------------------------------------------------- T32 arrival order


def _photo_calls(state: dict) -> list[str]:
    return [s.split(":", 1)[1] for s in state["steps_ran"] if s.startswith("photo_look:")]


@pytest.mark.parametrize("arrival", [(1, 2), (2, 1)])
def test_t32_two_replies_run_in_arrival_order_and_the_second_starts_from_the_first(
    tmp_path, masked12, arrival
):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7811")
    run(deps)
    photo = {1: "STORM-11-P25", 2: "STORM-11-P26"}
    first_job = queue_reply(deps, "RB-7811", arrival[0])
    second_job = queue_reply(deps, "RB-7811", arrival[1])
    summary, states = run(deps)
    assert summary["done"] == [first_job, second_job]  # one after the other, as they arrived
    assert model.looked_at() == [photo[arrival[0]], photo[arrival[1]]]
    first, second = states[first_job], states[second_job]
    assert _photo_calls(first) == [photo[arrival[0]]]
    assert _photo_calls(second) == [photo[arrival[1]]]
    # the second starts from the first one's results: its look is re-used, not re-done
    looks = {look["photo_id"]: look for look in second["photo_looks"]}
    assert looks[photo[arrival[0]]]["cached"] is True
    first_reply = f"RB-7811:after-{arrival[0]}"
    assert first_reply in {p["document_id"] for p in second["papers"]}
    assert first_reply in {p["document_id"] for p in first["papers"]}
    assert f"RB-7811:after-{arrival[1]}" not in {p["document_id"] for p in first["papers"]}
    assert second["evidence_version"] != first["evidence_version"]


# --------------------------------------------------------------------------- T36 stand-in model


def test_t36_every_job_takes_the_route_for_its_event_kind_with_a_stand_in_model(tmp_path, masked12):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    queued = replay.queue_morning(deps)
    summary, states = run(deps)
    assert queued and not summary["failed"] and not summary["capped"]
    assert {row["status"] for row in job_rows(deps)} <= {"done", "waiting"}
    assert {state["event_kind"] for state in states.values()} == {
        "report",
        "paper",
        "reply",
        "wake",
    }
    assert model.calls  # the stand-in was really asked
    assert sum(state["model_calls"] for state in states.values()) == len(model.calls)
    for state in states.values():
        steps = nodes(state["steps_ran"])
        assert steps[: len(FULL_ROUTE)] == FULL_ROUTE, steps
        order = CHECKS + ["limits", "request_draft", "write_findings"]
        positions = [steps.index(s) for s in order]
        assert positions == sorted(positions), steps
        looks = [i for i, s in enumerate(steps) if s == "photo_look"]
        assert all(steps.index("photo_facts") < i < steps.index("complete") for i in looks)
    look_steps = [s for state in states.values() for s in state["steps_ran"] if "photo_look:" in s]
    assert len(look_steps) == len(set(look_steps)) == len(model.calls)  # one call per photo


# --------------------------------------------------------------------------- T38 surge replay

# Recorded from the code before T38 (commit 3954876^) on a freshly seeded desk; dtReceived is the
# day of the run, so it is checked for its MMDDYYYY form and left out of the comparison.
SURGE_BEFORE_T38 = [
    ("RB-7731", 201, {"status": "ACCEPTED", "claimNo": "JVM-CL-260017", "caseRef": "AS400-884017"}),
    (
        "RB-7731",
        200,
        {"status": "DUPLICATE", "claimNo": "JVM-CL-260017", "caseRef": "AS400-884017"},
    ),
    ("RB-7733", 201, {"status": "ACCEPTED", "claimNo": "JVM-CL-260018", "caseRef": "AS400-884018"}),
    (
        "RB-7731",
        409,
        {
            "status": "CONFLICT",
            "errCd": "PAYLOADDRIFT",
            "errMsg": "This submissionId was already accepted with different content; "
            "the original claim stands.",
            "claimNo": "JVM-CL-260017",
        },
    ),
    (
        "RB-7732",
        422,
        {
            "status": "REJECTED",
            "errCd": "NOPOLICY",
            "errMsg": "An active policy is required before a claim can be created.",
        },
    ),
    ("RB-7735", 201, {"status": "ACCEPTED", "claimNo": "JVM-CL-260019", "caseRef": "AS400-884019"}),
    (
        "RB-7734",
        422,
        {
            "status": "REJECTED",
            "errCd": "BADCAUSE",
            "errMsg": "Loss cause 'TREE09' is not a Polaris cause code.",
        },
    ),
    (
        "RB-7736",
        422,
        {"status": "REJECTED", "errCd": "BADDATE", "errMsg": "dtIncident must be MMDDYYYY."},
    ),
]


def test_t38_the_surge_replay_acks_and_v1_replies_are_the_same_as_before_t38(
    tmp_path, monkeypatch, capsys
):
    settings = Settings(
        database_path=tmp_path / "desk.db",
        session_secret="test-only-secret",  # noqa: S106
        environment_name="test",
        seed_on_start=True,
    )
    seed_database(settings.database_path)
    fixture = FIXTURES_DIR / "fnol_v1" / "surge_wind_event.jsonl"
    replies = []
    with TestClient(create_app(settings)) as client:
        for line in fixture.read_text().splitlines():
            payload = json.loads(line)
            response = client.post(
                "/api/v1/fnol", json=payload, headers={"X-Bridge-Key": settings.bridge_key}
            )
            body = response.json()
            assert body.pop("msgVersion") == "fnol-ack/v1"
            received = body.pop("dtReceived", None)
            assert received is None or re.fullmatch(r"\d{8}", received)
            replies.append((payload["submissionId"], response.status_code, body))
    assert replies == SURGE_BEFORE_T38

    # the operator's own command prints the same acknowledgements
    from scripts import pressure

    monkeypatch.setenv("LOSS_DESK_DB", str(tmp_path / "surge.db"))
    monkeypatch.setenv("LOSS_DESK_OUTBOX_LEDGER", str(tmp_path / "ledger.log"))
    pressure.run_surge()
    printed = re.findall(r"^\s+(RB-\d+)\s+HTTP (\d+)\s+(\S+) (\S*)$", capsys.readouterr().out, re.M)
    expected = [
        (sid, str(code), body["status"], body.get("errCd") or body.get("claimNo", ""))
        for sid, code, body in SURGE_BEFORE_T38
    ]
    assert printed == expected
