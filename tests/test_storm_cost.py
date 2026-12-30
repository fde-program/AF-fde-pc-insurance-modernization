"""T34: cost per storm claim, photos, reruns and retries included."""

from __future__ import annotations

import re

from app.storm_pipeline import cost
from app.storm_pipeline.store import Store
from tests.storm_support import (
    FakeModel,
    answer_for,
    make_deps,
    queue_reply,
    queue_report,
    run,
)


def _costs(deps, claims):
    return cost.claim_costs(deps.store_path, deps.report_db, claims)


def test_a_claims_total_is_the_sum_of_its_calls_reruns_and_retries_included(tmp_path, masked12):
    model = FakeModel(masked12[0], fail_first=1)
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7811")
    queue_reply(deps, "RB-7811", 1)
    queue_reply(deps, "RB-7811", 2)
    run(deps)
    calls = Store(deps.store_path).calls("RB-7811")
    assert {c["step"] for c in calls} == {"photo_look"}
    c = _costs(deps, ["RB-7811"])["RB-7811"]
    assert c.calls == len(calls) == 3  # P25 timed out once then answered, P26 once
    assert c.retries == 1 and c.reruns == 2
    assert c.unknown_calls == 1  # the timed-out try has no token count: unknown, never $0
    assert c.usd(0.06, 0.24) is None
    assert "unknown" in cost.render({"RB-7811": c}, "test")


def test_cheap_model_only_versus_sent_to_a_person(tmp_path, masked12):
    unclear = {**answer_for("STORM-02-P04"), "view": "unclear"}
    clear = {
        p: {**answer_for(p), "view": "shows_reported_damage"}
        for p in ("STORM-07-P15", "STORM-07-P16")
    }
    model = FakeModel(masked12[0], answers={"STORM-02-P04": unclear, **clear})
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")
    queue_report(deps, "RB-7807")
    run(deps)
    costs = _costs(deps, ["RB-7802", "RB-7807"])
    assert not costs["RB-7802"].cheap_only
    assert costs["RB-7807"].cheap_only
    text = cost.render(costs, "test")
    assert "| RB-7802 |" in text and "sent to a person" in text and "cheap model only" in text
    c = costs["RB-7807"]
    assert c.tokens_in == 2 * 1800 and c.tokens_out == 2 * 100
    assert abs(c.usd(0.06, 0.24) - (3600 * 0.06 + 200 * 0.24) / 1e6) < 1e-12


def test_a_claim_with_no_photos_shows_zero_calls_and_zero_dollars(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7814")
    run(deps)
    c = _costs(deps, ["RB-7814"])["RB-7814"]
    assert c.calls == 0 and c.usd(0.06, 0.24) == 0.0
    assert "| RB-7814 | 1 (0) | 0 (0) | 0 / 0 | 0 | $0.00000 | no model used |" in cost.render(
        {"RB-7814": c}, "test"
    )


def test_the_report_has_ids_and_numbers_only_and_the_storm_totals(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    for claim in ("RB-7801", "RB-7812"):
        queue_report(deps, claim)
    run(deps)
    text = cost.render(_costs(deps, ["RB-7801", "RB-7812"]), "test")
    rows = [line for line in text.splitlines() if line.startswith("| RB-")]
    for row in rows:
        assert re.fullmatch(r"\| RB-78\d\d \|[ 0-9().,/|$a-z+]+\|", row), row
    assert "Worst case per claim at the 20,000-token cap" in text
    assert "$0.0048" in text and "100 claims all at the cap: $0.48" in text
    assert "A storm of 100 claims" in text


def test_with_the_model_off_every_claim_is_zero_and_says_no_model_was_used(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7811")
    run(deps)
    text = cost.render(_costs(deps, ["RB-7811"]), "test")
    assert "No model was used: every claim is $0." in text
