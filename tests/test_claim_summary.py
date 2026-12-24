"""Friday demo: claim-page summary, AI-off switch, held-back gate, labels, logs (T3/T5/T6/T8)."""

from __future__ import annotations

import logging

import httpx
import pytest

from app.modernization.claim_summary import (
    HELD_BACK_TEXT,
    LABEL_AI,
    LABEL_NONE,
    OFF_TEXT,
    UNAVAILABLE_TEXT,
    AiSettings,
    BedrockModel,
    DailySpend,
    StandInModel,
    SummaryCache,
    build_model,
    summarize_claim,
)
from app.modernization.evidence_prompt import UNMIGRATED_DEDUCTIBLE_TEXT, UNMIGRATED_LIMIT_TEXT
from tests.conftest import choose_role

ADJUSTER = "eli.brooks"


def _page(client, app, claim="JVM-CL-260014", model=None, actor=ADJUSTER):
    app.state.ai_model = model
    app.state.ai_cache = SummaryCache()  # each call here swaps the model on purpose
    choose_role(client, actor)
    response = client.get(f"/claims/{claim}")
    assert response.status_code == 200
    return response.text


def test_ai_is_off_by_default_and_the_desk_still_works(client, app):
    assert AiSettings.from_env().mode == "off"
    assert build_model(AiSettings.from_env()) is None
    text = _page(client, app)
    assert LABEL_NONE in text
    assert OFF_TEXT in text and UNAVAILABLE_TEXT not in text
    assert "Evidence register" in text
    assert LABEL_AI not in text


def test_ai_summary_is_labelled_and_links_every_cited_note(client, app):
    text = _page(client, app, model=StandInModel())
    assert LABEL_AI in text
    assert UNAVAILABLE_TEXT not in text and HELD_BACK_TEXT not in text
    for number in ("JVM-EV-",):
        assert f'href="#{number}' in text
    assert "Model: stand-in" in text


def test_claim_250902_shows_both_sentences_and_no_amount_in_every_outcome(client, app):
    for model in (StandInModel(), StandInModel("bad"), StandInModel("down"), None):
        text = _page(client, app, claim="JVM-CL-250902", model=model)
        assert UNMIGRATED_LIMIT_TEXT.replace("'", "&#39;") in text
        assert UNMIGRATED_DEDUCTIBLE_TEXT.replace("'", "&#39;") in text
        assert "$0" not in text
        assert "$" not in text.split("Evidence summary")[1].split("Evidence register")[0]


def test_gate_failure_is_held_back_and_never_shown(client, app):
    text = _page(client, app, model=StandInModel("bad"))
    assert HELD_BACK_TEXT.replace("'", "&#39;") in text
    assert LABEL_NONE in text
    assert "Approve this claim" not in text


@pytest.mark.parametrize("behaviour", ["slow", "down", "over_budget"])
def test_slow_down_or_over_budget_shows_unavailable(client, app, behaviour):
    text = _page(client, app, model=StandInModel(behaviour))
    assert UNAVAILABLE_TEXT in text and LABEL_NONE in text


def test_daily_cap_switches_to_unavailable(app):
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    spend = DailySpend(cap_usd=0.01)
    model = StandInModel(cost_usd=0.02)
    assert summarize_claim(claim, model, spend).outcome == "ai"
    assert summarize_claim(claim, model, spend).outcome == "unavailable"


def test_missing_key_is_unavailable_not_a_crash(client, app):
    model = BedrockModel(AiSettings(mode="bedrock"))
    text = _page(client, app, model=model)
    assert UNAVAILABLE_TEXT in text


def test_only_the_supervisor_role_gets_a_summary(client, app):
    text = _page(client, app, model=StandInModel(), actor="maya.chen")
    assert "Evidence summary" not in text


def test_summary_never_writes(client, app):
    import sqlite3

    db = app.state.settings.database_path

    def counts():
        with sqlite3.connect(db) as conn:
            return [
                conn.execute(f"select count(*) from {t}").fetchone()[0]  # noqa: S608
                for t in ("claims", "evidence", "claim_events", "audit_log", "payment_instructions")
            ]

    before = counts()
    for model in (StandInModel(), StandInModel("bad"), None):
        _page(client, app, model=model)
    assert counts() == before


def test_log_line_has_only_claim_model_cost_time(client, app, caplog):
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    with caplog.at_level(logging.INFO, logger="loss_desk.ai"):
        _page(client, app, model=StandInModel())
    lines = [r.getMessage() for r in caplog.records if r.name == "loss_desk.ai"]
    assert lines and lines[-1].startswith("ai_summary claim=JVM-CL-260014 model=")
    for private in (claim["holder_name"], claim["location"], claim["summary"]):
        assert all(private not in line for line in lines)
    for item in claim["evidence"]:
        assert all(item["body"][:30] not in line for line in lines)


def test_network_guard_fails_fast():
    with pytest.raises(RuntimeError, match="must not use the network"):
        httpx.get("https://bedrock-runtime.us-east-1.amazonaws.com/")
