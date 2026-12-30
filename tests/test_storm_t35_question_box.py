"""T35: the adjuster questions a flagged claim. Flag panel, reject from the desk, question box.

Fake models only (SavedAnswers and a counting stand-in); no test makes a network call.
"""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.auth import COOKIE_NAME, csrf_token
from app.domain import Actor, Role
from app.modernization.evidence_prompt import AS400_REF, DECISION_WORDS
from app.storm_pipeline import events, facts
from app.storm_pipeline import question_box as box
from app.storm_pipeline.assistant_loop import SavedAnswers
from app.storm_pipeline.config import Deps
from app.storm_pipeline.tools import report
from tests.storm_support import copy_db, make_deps, queue_report, run

ELI = Actor("eli.brooks", "Eli Brooks", Role.ADJUSTER, "Claims adjuster")
CLIENT_SENTENCE = "The dwelling limit never came over from the old system, so it can't be shown."
FLAG = "same-number-two-totals:INV-3105"
REASON = "Glazier confirmed the second total by phone"
PLUMBING = {"load", "hold_check", "send_request"}  # every job runs these around its work


class CountingModel(SavedAnswers):
    """SavedAnswers that counts every model call."""

    calls: int = 0

    def turn(self, system, messages, tools):
        self.calls += 1
        return super().turn(system, messages, tools)


def _storm(root, masked12):
    deps = make_deps(root, masked12)
    events.enqueue_paper("RB-7833", "JVM-EV-262218", "2026-11-13", deps.report_db)
    queue_report(deps, "RB-7812", "2026-11-30")
    summary, _ = run(deps)
    assert not summary["failed"]
    return deps


@pytest.fixture(scope="module")
def storm(tmp_path_factory, masked12):
    return _storm(tmp_path_factory.mktemp("t35"), masked12)


def _client(app, deps):
    app.state.storm_report_db = deps.report_db
    app.state.storm_store_path = deps.store_path
    return TestClient(app)


@pytest.fixture
def desk(app, storm):
    with _client(app, storm) as client:
        yield client, app


def _sign_in(client, who):
    client.cookies.set(COOKIE_NAME, who)


def _post(client, app, who, url, **data):
    _sign_in(client, who)
    token = csrf_token(app.state.settings.session_secret, who)
    return client.post(url, data={**data, "csrf": token})


def _places(deps, desk_db=None):
    return box.Places(
        fixtures=deps.fixtures,
        report_db=deps.report_db,
        desk_db=desk_db,
        store_path=deps.store_path,
    )


def _holder(policy):
    row = facts.storm_files(Deps().fixtures)["policies"][policy]
    return row[-1]["holder_name"], row[-1]["property_address"]


# ---- Box 1: RB-7833's invoice flag panel, no model call ---------------------------------------


def test_rb7833_flag_panel_shows_both_copies_of_inv_3105_and_makes_no_model_call(desk):
    client, app = desk
    model = CountingModel([[("claim_findings", {})]])
    app.state.storm_question_model = model
    _sign_in(client, "eli.brooks")
    listed = client.get("/storm/claims/RB-7833/flags").json()
    assert FLAG in [f["id"] for f in listed["flags"]]
    panel = client.get(f"/storm/claims/RB-7833/flags/{FLAG}").json()
    assert panel["rule"] == "same-number-two-totals" and panel["kind"] == "fraud_flag"
    copies = [(p["id"], p["number"], p["total"], p["arrived"]) for p in panel["papers"]]
    assert copies == [
        ("JVM-EV-262118", "INV-3105", "$1,240.00", "2026-11-06"),
        ("JVM-EV-262218", "INV-3105", "$2,240.00", "2026-11-13"),
    ]
    assert [c["total"] for c in panel["compared"]] == ["$1,240.00", "$2,240.00"]
    assert model.calls == 0


# ---- Box 2: reject from the desk; who from the sign-in; return job ---------------------------


def test_reject_from_the_desk_keeps_who_when_why_and_the_return_job_reruns_paper_checks(
    app, tmp_path, masked12
):
    deps = _storm(tmp_path, masked12)
    with _client(app, deps) as client:
        url = "/storm/claims/RB-7833/reject"
        # No sign-in, no form token, the wrong role, no reason: refused, nothing stored.
        client.cookies.clear()
        assert client.post(url, data={"finding": FLAG, "reason": REASON}).status_code == 401
        _sign_in(client, "eli.brooks")
        bad = {"finding": FLAG, "reason": REASON, "csrf": "forged"}
        assert client.post(url, data=bad).status_code == 403
        assert (
            _post(client, app, "theo.martin", url, finding=FLAG, reason=REASON).status_code == 403
        )
        assert _post(client, app, "eli.brooks", url, finding=FLAG, reason=" ").status_code == 422
        assert report.claim_view("RB-7833", db=deps.report_db)["findings"][0]["history"] == []
        # A typed name is ignored: who comes from the sign-in.
        sent = _post(
            client, app, "eli.brooks", url, finding=FLAG, reason=REASON, by="Someone Else"
        ).json()
    assert sent["ok"] and sent["status"] == "returned" and sent["returned"] == 1
    flag = {f["id"]: f for f in report.claim_view("RB-7833", db=deps.report_db)["findings"]}[FLAG]
    (decision,) = flag["history"]
    assert decision["decided_by"] == "eli.brooks"
    assert decision["reason"] == REASON
    assert decision["at"] and decision["action"] == "reject"
    _, states = run(deps)
    steps = states[sent["job_id"]]["steps_ran"]
    assert [s for s in steps if s not in PLUMBING] == ["paper_checks", "write_findings"]
    assert steps == ["load", "hold_check", "paper_checks", "write_findings", "send_request"]
    conn = sqlite3.connect(app.state.settings.database_path)
    audit = conn.execute(
        "SELECT actor_id, action, details_json FROM audit_log WHERE action LIKE 'storm.flag%'"
        " ORDER BY id"
    ).fetchall()
    conn.close()
    assert [(a, b) for a, b, _ in audit] == [
        ("eli.brooks", "storm.flag_reject_requested"),
        ("eli.brooks", "storm.flag_rejected"),
    ]
    assert REASON not in json.dumps(audit)


# ---- Box 3: "any past claim on this roof?" on RB-7812 ----------------------------------------


def test_any_past_claim_on_this_roof_runs_past_claims_once_and_names_260630_with_no_status(desk):
    client, app = desk
    words = "Yes: JVM-CL-260630, dated 2026-06-14, a windstorm claim on the roof."
    model = CountingModel(
        [
            [("past_claims", {})],
            [("answer", {"text": words, "sources": ["JVM-CL-260630"]})],
        ]
    )
    app.state.storm_question_model = model
    reply = _post(
        client,
        app,
        "eli.brooks",
        "/storm/claims/RB-7812/question",
        question="any past claim on this roof?",
    ).json()
    assert reply["tool_calls"] == ["past_claims"]
    assert "JVM-CL-260630" in reply["answer"] and "2026-06-14" in reply["answer"]
    assert not reply["withheld"]
    assert not box.STATUS_WORDS.search(reply["answer"])
    assert not DECISION_WORDS.search(reply["answer"])
    (result,) = [b for turn in model.seen for b in turn]
    shown = json.loads(result["content"])
    assert shown == [
        {
            "claim": "JVM-CL-260630",
            "date": "2026-06-14",
            "cause": "Windstorm",
            "location_group": "roof",
        }
    ]
    for word in ("DENIED", "decision", "paid", "summary", "Wear and age", "shingles"):
        assert word not in result["content"]


# ---- Box 4: an unknown tool or another claim is refused and nothing is read ------------------


def test_an_unknown_tool_or_another_claim_is_refused_and_nothing_is_read(storm):
    question = box.QuestionBox(_places(storm), "RB-7812", ELI)
    model = SavedAnswers(
        [
            [("all_claims_in_the_desk", {"policy": "any"})],
            [("past_claims", {"claim": "RB-7804"})],
            [("paper_fields", {"claim": "JVM-CL-248003"})],
        ]
    )
    answer = question.ask(model, "any past claim on this roof?")
    assert question.reads == 0 and question.seen == set()
    assert answer.tool_calls == [] and not answer.sources
    errors = [b["content"] for turn in model.seen for b in turn if b.get("is_error")]
    assert errors == [
        "There is no tool called all_claims_in_the_desk.",
        "This box answers about RB-7812 only. Nothing was read.",
        "This box answers about RB-7812 only. Nothing was read.",
    ]
    assert "JVM-CL-260630" not in json.dumps(model.seen)
    assert "isn't" in answer.text or "couldn't" in answer.text


def test_the_box_has_no_tool_that_writes_sends_or_decides(storm):
    names = {t.name for t in box.QuestionBox(_places(storm), "RB-7812", ELI).tools()}
    assert names == {
        "claim_findings",
        "paper_fields",
        "past_claims",
        "work_records",
        "maker_notices",
        "answer",
    }


# ---- Box 5: answers pass DECISION_WORDS, no policyholder detail, tool results too ------------


EVERY_TOOL = [
    ("claim_findings", {}),
    ("paper_fields", {}),
    ("past_claims", {}),
    ("work_records", {}),
    ("maker_notices", {}),
]


@pytest.mark.parametrize("claim", ["RB-7833", "RB-7812"])
def test_tool_results_the_model_saw_hold_no_policyholder_detail_and_the_answer_passes(storm, claim):
    question = box.QuestionBox(_places(storm), claim, ELI)
    rep = facts.report_for(facts.storm_files(storm.fixtures), claim)
    holder, address = _holder(rep["polNo"])
    model = SavedAnswers(
        [
            EVERY_TOOL,
            [
                (
                    "answer",
                    {"text": "Two papers are on file.", "sources": [question_source(storm, claim)]},
                )
            ],
        ]
    )
    answer = question.ask(model, "what is on file?")
    assert answer.tool_calls == [name for name, _ in EVERY_TOOL]
    seen = json.dumps(model.seen)
    for detail in (holder, address, address.split(",")[0], rep["polNo"]):
        assert detail.lower() not in seen.lower()
    for word in holder.split():
        assert word not in seen
    assert not AS400_REF.search(seen) and "AS400" not in seen
    assert rep["lossDesc"] not in seen  # no narrative
    assert '"body"' not in seen and "title" not in seen  # no paper body
    assert not DECISION_WORDS.search(answer.text) and not answer.withheld


def question_source(deps, claim):
    return {"RB-7833": "JVM-EV-262118", "RB-7812": "JVM-EV-262111"}[claim]


@pytest.mark.parametrize(
    "words",
    [
        "The roof claim JVM-CL-260630 was denied.",
        "JVM-CL-260630 should be paid.",
        "JVM-CL-260630 is closed.",
        "JVM-CL-260630 is on {holder}'s policy.",
        "JVM-CL-260630 is at {street}.",
        "JVM-CL-260630 has legacy reference AS400-000000.",
    ],
)
def test_an_answer_with_decision_status_or_personal_words_is_withheld(storm, words):
    question = box.QuestionBox(_places(storm), "RB-7812", ELI)
    holder, address = _holder(question.policy_number)
    text = words.format(holder=holder, street=address.split(",")[0])
    model = SavedAnswers(
        [[("past_claims", {})], [("answer", {"text": text, "sources": ["JVM-CL-260630"]})]]
    )
    answer = question.ask(model, "any past claim on this roof?")
    assert answer.withheld and answer.text == box.WITHHELD
    assert text not in answer.text and not DECISION_WORDS.search(answer.text)


def test_a_question_with_the_policyholders_name_never_reaches_the_model(storm):
    question = box.QuestionBox(_places(storm), "RB-7812", ELI)
    holder, _ = _holder(question.policy_number)
    model = CountingModel([[("past_claims", {})]])
    answer = question.ask(model, f"did {holder} claim before?")
    assert answer.text == box.ASK_WITHOUT_DETAILS and model.calls == 0


# ---- No case, failure case, 250902 ------------------------------------------------------------


def test_no_model_the_box_says_the_ai_is_off_and_the_panel_still_works(desk):
    client, app = desk
    app.state.storm_question_model = None
    reply = _post(
        client, app, "eli.brooks", "/storm/claims/RB-7833/question", question="why flagged?"
    ).json()
    assert reply["answer"] == box.AI_OFF and reply["available"] is False
    panel = client.get(f"/storm/claims/RB-7833/flags/{FLAG}")
    assert panel.status_code == 200 and len(panel.json()["papers"]) == 2


def test_a_claim_with_no_flags_says_nothing_flagged_and_offers_no_questions(desk):
    client, app = desk
    model = CountingModel([[("past_claims", {})]])
    app.state.storm_question_model = model
    _sign_in(client, "eli.brooks")
    listed = client.get("/storm/claims/RB-7814/flags").json()
    assert listed["flags"] == [] and listed["line"] == box.NOTHING_FLAGGED
    reply = _post(
        client, app, "eli.brooks", "/storm/claims/RB-7814/question", question="anything?"
    ).json()
    assert reply["answer"] == box.NOTHING_FLAGGED and model.calls == 0


def test_only_adjusters_and_only_storm_claims(desk):
    client, app = desk
    _sign_in(client, "theo.martin")
    assert client.get(f"/storm/claims/RB-7833/flags/{FLAG}").status_code == 403
    _sign_in(client, "eli.brooks")
    assert client.get("/storm/claims/RB-0000/flags").status_code == 404
    url = "/storm/claims/RB-7833/question"
    assert client.post(url, data={"question": "why?", "csrf": "forged"}).status_code == 403


def test_past_claims_on_rb7804s_policy_give_250902_the_clients_sentence_never_0(
    storm, desk_db, tmp_path
):
    question = box.QuestionBox(_places(storm, copy_db(desk_db, tmp_path)), "RB-7804", ELI)
    past = {c["claim"]: c for c in question.past_claims()}
    assert past["JVM-CL-250902"]["coverage"].startswith(CLIENT_SENTENCE)
    shown = json.dumps(past)
    assert "$0" not in shown and "AS400" not in shown and "status" not in shown
    assert set(past["JVM-CL-250902"]) == {"claim", "date", "cause", "location_group", "coverage"}


def test_a_reject_whose_second_audit_line_fails_says_so_instead_of_a_bare_success(
    app, tmp_path, masked12, monkeypatch
):
    # Codex, 30 Dec: the report's rejection and the desk's audit are separate writes.
    from app.routes import storm_flags

    deps = _storm(tmp_path, masked12)
    real = storm_flags._audit
    monkeypatch.setattr(
        storm_flags,
        "_audit",
        lambda request, actor, action, claim, details: (
            False
            if action == "storm.flag_rejected"
            else real(request, actor, action, claim, details)
        ),
    )
    with _client(app, deps) as client:
        url = "/storm/claims/RB-7833/reject"
        response = _post(client, app, "eli.brooks", url, finding=FLAG, reason=REASON)
    assert response.status_code == 202
    body = response.json()
    assert body["desk_audit"] == "missing" and body["status"] == "returned"
    flag = {f["id"]: f for f in report.claim_view("RB-7833", db=deps.report_db)["findings"]}[FLAG]
    assert flag["history"][0]["decided_by"] == "eli.brooks"  # who, when and why still kept
