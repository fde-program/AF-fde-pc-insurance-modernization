"""PR #9 review fixes: narrower decision filter, and one model call per claim + evidence version."""

from __future__ import annotations

import pytest

from app.modernization.claim_summary import (
    DECISION_QUESTION,
    DailySpend,
    StandInModel,
    SummaryCache,
    summarize_claim,
)
from tests.conftest import choose_role, csrf_from


@pytest.mark.parametrize(
    "question",
    [
        "status of the roof estimate",
        "is the repair estimate paid",
        "was the contractor paid a deposit",
        "what does the estimate cover",
        "was the vehicle moving?",
    ],
)
def test_questions_about_notes_go_to_the_search(question):
    assert not DECISION_QUESTION.search(question)


@pytest.mark.parametrize(
    "question",
    [
        "Will we pay this?",
        "Was this approved?",
        "Is this claim covered?",
        "What's the claim status?",
        "Should we settle it?",
        "Has it been denied",
        "what was the decision",
    ],
)
def test_questions_about_the_claim_outcome_get_the_fixed_reply(question):
    assert DECISION_QUESTION.search(question)


class CountingModel(StandInModel):
    """StandInModel already counts its calls (``calls``) since Day 4's retry."""


def test_reload_uses_the_cached_summary(app):
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    model, cache, spend = CountingModel(), SummaryCache(), DailySpend(cap_usd=20)
    first = summarize_claim(claim, model, spend, cache)
    second = summarize_claim(claim, model, spend, cache)
    assert model.calls == 1
    assert first == second and first.outcome == "ai"


def test_new_or_reviewed_note_calls_the_model_again(client, app):
    model = CountingModel()
    app.state.ai_model = model
    choose_role(client, "eli.brooks")
    page = client.get("/claims/JVM-CL-260014")
    client.get("/claims/JVM-CL-260014")
    assert model.calls == 1
    client.post(
        "/claims/JVM-CL-260014/evidence",
        data={
            "csrf": csrf_from(page),
            "title": "Follow-up photo note",
            "category": "photo_note",
            "source": "Adjuster visit",
            "body": "Tarp still in place on the detached garage roof.",
        },
    )
    client.get("/claims/JVM-CL-260014")
    assert model.calls == 2


def test_unavailable_is_not_cached(app):
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    cache, spend = SummaryCache(), DailySpend(cap_usd=20)
    assert summarize_claim(claim, StandInModel("down"), spend, cache).outcome == "unavailable"
    assert summarize_claim(claim, StandInModel(), spend, cache).outcome == "ai"


def test_held_back_is_cached_so_reloads_do_not_spend_again(app):
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    cache, spend = SummaryCache(), DailySpend(cap_usd=20)
    bad = StandInModel("bad", cost_usd=0.5)
    summarize_claim(claim, bad, spend, cache)
    summarize_claim(claim, bad, spend, cache)
    # First load: the answer and its one retry are both billed (Day 4). The reload is free.
    assert spend.spent_usd == pytest.approx(1.0)
    assert bad.calls == 2
