"""Codex's whole-branch review (28 Dec): a resumed send re-checks the claim, and a report with no
readable loss date doesn't crash the policy lookup."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.domain import Actor, Role
from app.storm_pipeline import facts, holds
from app.storm_pipeline.store import Store
from tests.storm_support import FakeModel, copy_db, make_deps, queue_report, run

NINE_AM = datetime(2026, 11, 6, 14, 0, tzinfo=UTC)  # 9 AM in Detroit (EST)
THEO = Actor("theo.martin", "Theo Martin", Role.TECHNICAL_LEAD, "Technical lead")


@pytest.fixture
def desk(tmp_path, desk_db):
    return copy_db(desk_db, tmp_path)


def test_a_send_resumed_after_sending_was_switched_off_is_not_sent(tmp_path, masked12, desk):
    store = Store(tmp_path / "pipeline.sqlite")
    crashed = []

    def fault(at):
        if at == "send_request:planned" and not crashed:
            crashed.append(at)
            assert holds.switch_sending(store, THEO, True).ok  # changes while the job is down
            raise RuntimeError("died after the plan, before the send")

    deps = make_deps(
        tmp_path,
        masked12,
        app_db=desk,
        model=FakeModel(masked12[0]),
        clock=lambda: NINE_AM,
        outbox_dir=tmp_path / "outbox",
        fault=fault,
    )
    queue_report(deps, "RB-7811")
    _, states = run(deps)
    assert crashed
    (held,) = states[1]["sends"]
    assert held["status"] == "held_back"
    assert held["rule"] == "sending switched off by the storm lead"
    assert not (tmp_path / "outbox").exists() or not list((tmp_path / "outbox").glob("*.txt"))
    # The held decision is kept: switching sending back on can't revive that plan.
    (plan,) = [p for p in store_plans(store) if p["claim"] == "RB-7811"]
    assert plan["decision"] == "held:sending switched off by the storm lead"
    assert plan["send_key"] is None
    assert store.planned_sends("RB-7811") == []


def store_plans(store: Store) -> list[dict]:
    with store.connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM request_decisions")]


@pytest.mark.parametrize("raw", [None, "", "13452026", "not a date"])
def test_no_readable_loss_date_cites_no_policy_document_and_does_not_crash(raw):
    on = facts.loss_date({} if raw is None else {"dtIncident": raw})
    assert on is None
    found = facts.policy_document("JVM-HO-000000", on)
    assert found["document_id"] is None and found["on"] is None
