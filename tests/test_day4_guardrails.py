"""Day 4: refusal check first, one bounded retry with feedback, cache-friendly prefix."""

from __future__ import annotations

import logging

import pytest

from app.modernization.claim_summary import (
    HELD_BACK_TEXT,
    LABEL_AI,
    MAX_RETRIES,
    DailySpend,
    ModelReply,
    StandInModel,
    is_refusal,
    summarize_claim,
)
from app.modernization.evidence_prompt import build_messages
from app.repositories import Repositories
from app.seed import seed_database


@pytest.fixture
def repos(tmp_path):
    path = tmp_path / "day4.db"
    seed_database(path)
    return Repositories(path)


def _run(repos, behaviour, claim="JVM-CL-260014", cost=0.01, cap=20.0):
    model = StandInModel(behaviour, cost_usd=cost)
    view = summarize_claim(repos.get_claim(claim), model, DailySpend(cap_usd=cap))
    return model, view


def test_wrong_first_answer_is_fixed_by_one_retry(repos, caplog):
    caplog.set_level(logging.INFO, logger="loss_desk.ai")
    model, view = _run(repos, "bad_once")
    assert view.outcome == "ai" and view.label == LABEL_AI
    assert model.calls == 2
    assert view.cost_usd == pytest.approx(0.02)  # both tries are billed
    assert "tries=2" in caplog.text


def test_retry_feeds_back_the_problems_at_the_end_of_the_prompt(repos):
    model, _ = _run(repos, "bad_once")
    retry = model.last_request["messages"][0]["content"]
    assert retry.rstrip().endswith("Fix only these problems.")
    assert "rule: decision wording" in retry
    assert retry.index("</claim_data>") < retry.index("Your last answer failed")


def test_retry_budget_is_capped(repos):
    model, view = _run(repos, "bad")
    assert view.outcome == "held_back" and view.message == HELD_BACK_TEXT
    assert model.calls == MAX_RETRIES + 1 == 2


def test_refusal_is_held_back_without_retry(repos):
    model, view = _run(repos, "refuse")
    assert view.outcome == "held_back"
    assert model.calls == 1


def test_cut_off_answer_counts_as_refusal_and_is_not_parsed(repos):
    model, view = _run(repos, "truncated")
    assert view.outcome == "held_back"
    assert model.calls == 1


def test_no_retry_when_the_daily_cap_is_reached(repos):
    model, view = _run(repos, "bad", cost=5.0, cap=5.0)
    assert view.outcome == "held_back"
    assert model.calls == 1


@pytest.mark.parametrize(
    ("text", "stop", "refused"),
    [
        ("I can't help with that.", "end_turn", True),
        ("Sorry, I won't do that.", "end_turn", True),
        ("", "end_turn", True),
        ('{"claim_number": "JVM-CL-260014"}', "end_turn", False),
        ('{"claim_number": "JVM', "max_tokens", True),
        ('{"x": 1}', "guardrail_intervened", True),
    ],
)
def test_is_refusal(text, stop, refused):
    assert is_refusal(ModelReply(text, "m", 0.0, stop)) is refused


def test_prompt_prefix_is_identical_across_claims_so_it_can_be_cached(repos):
    first = build_messages(repos.get_claim("JVM-CL-260014"))
    second = build_messages(repos.get_claim("JVM-CL-250902"))
    assert first["system"] == second["system"]
    a = first["messages"][0]["content"]
    b = second["messages"][0]["content"]
    cut = a.index("<claim_data>")
    assert cut == b.index("<claim_data>")
    assert a[:cut] == b[:cut]  # nothing claim-specific or time-based above the cache point
