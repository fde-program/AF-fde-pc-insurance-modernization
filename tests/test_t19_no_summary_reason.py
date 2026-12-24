"""T19: when there's no AI summary, the adjuster sees one plain reason."""

from __future__ import annotations

import pytest

from app.modernization.claim_summary import (
    REASON_BUDGET,
    REASON_CHECKS,
    REASON_DOWN,
    REASON_NO_KEY,
    REASON_OFF,
    REASON_SLOW,
    AiSettings,
    BedrockModel,
    DailySpend,
    StandInModel,
    SummaryCache,
    no_summary_label,
    summarize_claim,
)
from tests.conftest import choose_role


def summary(app, model, spend=None):
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    return summarize_claim(claim, model, spend or DailySpend(cap_usd=20.0), SummaryCache())


@pytest.mark.parametrize(
    ("model", "reason"),
    [
        (None, REASON_OFF),
        (StandInModel("slow"), REASON_SLOW),
        (StandInModel("down"), REASON_DOWN),
        (StandInModel("over_budget"), REASON_BUDGET),
        (StandInModel("bad"), REASON_CHECKS),
    ],
)
def test_each_outcome_names_its_reason(app, model, reason):
    view = summary(app, model)
    assert view.reason == reason
    assert view.label == no_summary_label(reason)


def test_missing_key_says_so(app):
    view = summary(app, BedrockModel(AiSettings(mode="bedrock")))
    assert view.reason == REASON_NO_KEY


def test_daily_budget_reason_and_count(app):
    spend = DailySpend(cap_usd=0.01)
    model = StandInModel(cost_usd=0.02)
    assert summary(app, model, spend).reason == ""
    assert summary(app, model, spend).reason == REASON_BUDGET
    summary(app, model, spend)
    assert spend.cap_hits == 2


def test_reason_is_shown_on_the_claim_page(client, app):
    app.state.ai_model = StandInModel("over_budget")
    app.state.ai_cache = SummaryCache()
    choose_role(client, "eli.brooks")
    text = client.get("/claims/JVM-CL-260014").text
    assert "No AI summary: today&#39;s AI budget is used up" in text


def test_reasons_carry_no_claim_details_or_internals():
    for reason in (REASON_OFF, REASON_NO_KEY, REASON_BUDGET, REASON_SLOW, REASON_DOWN):
        assert "JVM" not in reason and "Error" not in reason and "http" not in reason


def test_budget_hits_are_shown_to_dana_on_the_system_page(client, app):
    app.state.ai_spend.over_cap()  # sets today's date, so the count isn't reset on read
    app.state.ai_spend.cap_hits = 3
    choose_role(client, "theo.martin")
    page = client.get("/system").text
    assert "Skipped because today's AI budget was used up: <strong>3</strong>" in page


def test_new_reasons_carry_no_internals_either():
    from app.modernization.claim_summary import REASON_SETUP, REASON_TOO_LONG

    for reason in (REASON_SETUP, REASON_TOO_LONG):
        assert "JVM" not in reason and "Error" not in reason and "http" not in reason
