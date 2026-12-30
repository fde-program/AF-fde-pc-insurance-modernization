"""Frank, 28 Dec 11:41: the storm lead's morning list puts a safety risk first (T31) and says
plainly what is held, who has to lift it, since when and why (T33)."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.auth import COOKIE_NAME
from app.domain import Actor, Role
from app.storm_pipeline import facts, holds, morning_list, replay
from app.storm_pipeline.checks import safety_first
from app.storm_pipeline.store import Store
from scripts import storm_replay
from tests.storm_support import SET, FakeModel, findings, make_deps, run

ELI = Actor("eli.brooks", "Eli Brooks", Role.ADJUSTER, "Claims adjuster")
THEO = Actor("theo.martin", "Theo Martin", Role.TECHNICAL_LEAD, "Technical lead")
SAFETY = "customer reports a safety risk and has asked more than once"
CUSTOMER_WORDS = ("swinging", "kids", "third time", "somebody coming")


# ---- the code check on the text --------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "risk", "asked"),
    [
        ("I've got rain forecast on Thursday and a board swinging over my kids' door.", True, 0),
        ("This is the third time I'm asking. When is somebody coming? Just pay it.", False, 3),
        ("I asked you before and I'm still waiting.", False, 2),
        ("When does the money come?", False, 0),  # a plain question says nothing of before
        ("Can you send someone? I'm asking again.", False, 2),
        ("To be fair that corner has been hanging since the summer.", False, 0),
        ("We couldn't get a tarp, every store was out. The ceiling came down Wednesday.", False, 0),
        ("There are live wires down by the porch.", True, 0),
    ],
)
def test_the_words_and_the_ask_count(text, risk, asked):
    assert facts.safety_risk(text) is risk
    assert facts.asks(text) == asked


def test_across_every_storm_claim_only_rb7832_is_safety_first():
    files = facts.storm_files(SET)
    caught = []
    for sub, rep in files["reports"].items():
        papers = facts.papers_on_file(files, sub, None) + [
            facts.reply_facts(k, r) for k, r in files["replies"].items() if r["claim"] == sub
        ]
        state = {
            "papers": papers,
            "report_safety": facts.safety_risk(rep.get("lossDesc", "")),
            "report_asks": facts.asks(rep.get("lossDesc", "")),
        }
        if safety_first.flagged(state):
            caught.append(sub)
    assert caught == ["RB-7832"]


def _state(texts: list[str], report: str = "") -> dict:
    papers = [
        facts.paper_facts(
            {"document_id": f"D{n}", "kind": "customer_message", "body": text, "fields": {}}
        )
        for n, text in enumerate(texts)
    ]
    return {
        "papers": papers,
        "report_safety": facts.safety_risk(report),
        "report_asks": facts.asks(report),
    }


def test_two_unrelated_questions_and_a_risk_word_are_not_safety_first():
    """Codex P2: separate plain questions never add up to "asked more than once"."""
    state = _state(
        [
            "When does the money come?",
            "Can you send someone? There's a board swinging over the back door.",
        ],
        report="Who do I call about the fence?",
    )
    assert not safety_first.flagged(state)
    assert not safety_first.check(state)


def test_two_texts_that_both_name_the_risk_are_safety_first():
    state = _state(
        [
            "A board is swinging over the back door.",
            "That board is still swinging and it's dangerous.",
        ]
    )
    assert safety_first.flagged(state)
    assert safety_first.check(state)[0]["id"] == "safety-first"


def test_a_risk_with_a_text_that_says_it_asked_before_is_safety_first():
    assert safety_first.flagged(
        _state(["A board is swinging over the door.", "I asked before. Still nothing."])
    )
    assert not safety_first.flagged(_state(["A board is swinging over the door."]))


# ---- the morning list and the adjuster's file ------------------------------------------------


@pytest.fixture
def morning(tmp_path, masked12, caplog):
    caplog.set_level(logging.DEBUG)
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    store = Store(deps.store_path)
    assert holds.set_hold(store, ELI, "RB-7804", "Calling the customer back at noon").ok
    replay.queue_morning(deps, ("RB-7801", "RB-7804", "RB-7832"))
    _, states = run(deps)
    return deps, model, states, caplog


def test_safety_first_then_the_held_claim_then_the_rest(morning):
    deps, _, _, _ = morning
    hold = Store(deps.store_path).active_hold("RB-7804")
    lines = morning_list.lines(deps)
    assert lines[0] == f"RB-7832 {SAFETY}"
    assert lines[1] == (
        f"RB-7804 held by eli.brooks since {hold['set_at']}, reason: Calling the customer back"
        " at noon. Only eli.brooks, the adjuster who set it, can lift it."
    )
    assert lines[2].startswith("RB-7801 ") and "wait for the adjuster" in lines[2]
    assert len(lines) == 3


def test_safety_first_is_a_plain_finding_never_a_flag_on_the_customer(morning):
    deps, _, _, _ = morning
    found = findings(deps, "RB-7832")
    line = found["safety-first"]
    assert line["kind"] == "evidence" and line["step"] == "instruction_check"
    assert line["text"].startswith("Customer reports a safety risk and has asked more than once.")
    assert not [f for f in found.values() if f["kind"] == "fraud_flag"]
    assert "safety-first" not in findings(deps, "RB-7801")


def test_the_lines_go_at_the_top_of_the_adjusters_file(morning, tmp_path):
    deps, _, _, _ = morning
    pages = replay.render_pages(deps, ("RB-7801", "RB-7804", "RB-7832"), tmp_path / "pages")
    texts = {p.stem: p.read_text() for p in pages}
    head = texts["RB-7832"].split("</h1>\n", 1)[1]
    assert head.startswith(f'<p class="note"><strong>{SAFETY}</strong></p>')
    held = texts["RB-7804"].split("</h1>\n", 1)[1]
    assert held.startswith('<p class="note"><strong>held by eli.brooks since ')
    assert "Only eli.brooks, the adjuster who set it, can lift it." in held.split("\n", 1)[0]
    assert SAFETY not in texts["RB-7801"] and "held by" not in texts["RB-7801"]


def test_no_customer_text_reaches_a_model_a_log_line_or_the_state(morning):
    deps, model, states, caplog = morning
    outputs = [
        *morning_list.lines(deps),
        json.dumps(findings(deps, "RB-7832")),
        json.dumps(states, default=str),
        *(c["prompt"] for c in model.calls),
        caplog.text,
    ]
    for words in CUSTOMER_WORDS:
        assert not any(words in out for out in outputs), words


def test_only_the_setter_lifts_and_the_list_still_says_who(morning):
    deps, _, _, _ = morning
    store = Store(deps.store_path)
    refused = holds.lift_hold(store, THEO, "RB-7804")
    assert not refused.ok and refused.status == 403
    assert "Only eli.brooks" in morning_list.lines(deps)[1]
    assert holds.lift_hold(store, ELI, "RB-7804").ok
    assert not any("held by" in line for line in morning_list.lines(deps))


def test_the_replay_script_prints_the_morning_list(tmp_path, masked12, monkeypatch, capsys):
    deps = make_deps(tmp_path, masked12)
    monkeypatch.setattr(storm_replay, "deps_from_env", lambda: deps)
    monkeypatch.setenv(storm_replay.AI_SETTING, "off")
    assert 0 == storm_replay.main(
        ["--no-wait", "--out", str(tmp_path / "out"), "--also", "RB-7832"]
    )
    printed = capsys.readouterr().out
    listed = printed.split("Morning list", 1)[1].splitlines()[1:]
    assert listed[0] == f"  RB-7832 {SAFETY}"
    assert not any(words in printed for words in CUSTOMER_WORDS)


# ---- the hold view ---------------------------------------------------------------------------


@pytest.fixture
def desk(app, tmp_path):
    app.state.storm_store_path = tmp_path / "pipeline.sqlite"
    app.state.storm_report_db = tmp_path / "storm.sqlite"
    with TestClient(app) as client:
        yield client, app


def _get(client, who, url):
    client.cookies.set(COOKIE_NAME, who)
    return client.get(url)


def test_the_hold_view_says_who_lifts_it_since_when_and_why(desk):
    client, app = desk
    store = Store(app.state.storm_store_path)
    url = "/storm/claims/RB-7804/hold"
    assert _get(client, "theo.martin", url).json()["line"] == "not held"
    assert holds.set_hold(store, ELI, "RB-7804", "Waiting on the roofer").ok
    answer = _get(client, "theo.martin", url).json()
    assert answer["held"] and answer["set_by"] == "eli.brooks"
    assert answer["reason"] == "Waiting on the roofer" and answer["set_at"]
    assert answer["line"].endswith("Only eli.brooks, the adjuster who set it, can lift it.")
    assert _get(client, "maya.chen", url).status_code == 403
    assert _get(client, "eli.brooks", "/storm/claims/NOT-A-CLAIM/hold").status_code == 404
