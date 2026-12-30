"""Week 4 open boxes, part B: T31's "Doesn't flag" rows and item kinds, T35's unknown tool and
claim 250902.

The graph tests replay a handful of storm claims against a copy of the desk with two extra open
claims on RB-7812's policy (one older than the 30-day window, one inside it as the control), and
against a copy of the claims set with one paper sent twice at the same total.
"""

from __future__ import annotations

import json
import shutil
import sqlite3

import pytest

from app.config import Settings
from app.modernization.evidence_prompt import DECISION_WORDS, required_coverage_note
from app.seed import seed_database
from app.storm_pipeline import assistant_loop
from app.storm_pipeline.assistant_loop import NO_TOOL, SavedAnswers, ToolSpec
from app.storm_pipeline.checks import history
from app.storm_pipeline.review_assistant import ReviewAssistant
from scripts import claims_set, storm_addon
from tests.storm_support import (
    SET,
    FakeModel,
    copy_db,
    findings,
    make_deps,
    queue_report,
    run,
)

CLIENT_SENTENCE = "The dwelling limit never came over from the old system, so it can't be shown."
OLD_OPEN = "JVM-CL-299901"  # open, 39 days before the storm: outside the window
NEW_OPEN = "JVM-CL-299902"  # open, 24 days before the storm: the control, inside the window
CLAIMS = ["RB-7801", "RB-7803", "RB-7804", "RB-7808", "RB-7812", "RB-7842", "RB-7890"]


def _add_open_claim(db, number: str, incident_date: str) -> None:
    """A test-only open claim on RB-7812's policy, copied from its decided roof claim."""
    with sqlite3.connect(db) as conn:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(claims)") if r[1] != "id"]
        row = dict(
            zip(
                cols,
                conn.execute(
                    f"SELECT {', '.join(cols)} FROM claims WHERE claim_number = 'JVM-CL-260630'"  # noqa: S608
                ).fetchone(),
                strict=True,
            )
        )
        row.update(
            claim_number=number,
            incident_date=incident_date,
            status="SUBMITTED",
            decision=None,
            decision_reason=None,
            decided_at=None,
        )
        conn.execute(
            f"INSERT INTO claims ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",  # noqa: S608
            [row[c] for c in cols],
        )


@pytest.fixture(scope="module")
def storm(tmp_path_factory, desk_db, masked12):
    root = tmp_path_factory.mktemp("box-b")
    db = copy_db(desk_db, root)
    _add_open_claim(db, OLD_OPEN, "2026-09-20")
    _add_open_claim(db, NEW_OPEN, "2026-10-05")
    deps = make_deps(root, masked12, app_db=db, model=FakeModel(masked12[0]))
    for claim in CLAIMS:
        queue_report(deps, claim, "2027-01-31")
    summary, states = run(deps)
    assert not summary["failed"]
    return {"deps": deps, "states": {s["claim"]: s for s in states.values()}}


def _steps(storm, claim) -> list[str]:
    return [s.split(":", 1)[0] for s in storm["states"][claim]["steps_ran"]]


# ---- T31: "Doesn't flag" rows, run through the graph -------------------------------------------


def test_an_open_claim_older_than_30_days_doesnt_flag(storm):
    page = findings(storm["deps"], "RB-7812")
    assert "history_checks" in _steps(storm, "RB-7812")
    past = {p["claim_number"]: p for p in storm["states"]["RB-7812"]["past_claims"]}
    assert past[OLD_OPEN]["open"] and past[NEW_OPEN]["open"]  # both reached the check
    assert not [f for f in page if f.endswith(OLD_OPEN)], sorted(page)
    # the control: the same kind of claim inside the window is a note
    assert page[f"open-claim:{NEW_OPEN}"]["kind"] == "policy_note"


def test_the_30_day_window_edge():
    def found(incident_date: str) -> list:
        past = {
            "claim_number": "JVM-CL-1",
            "incident_date": incident_date,
            "cause": "Wind",
            "group": "roof",
            "open": True,
        }
        state = {"storm_date": "2026-10-29", "location_group": "roof", "past_claims": [past]}
        files = {"batches": {}, "notice_batches": [], "notices": {}}
        return [f["id"] for f in history.check(state, files, 30)]

    assert found("2026-09-29") == ["open-claim:JVM-CL-1"]  # 30 days: inside
    assert found("2026-09-28") == []  # 31 days: older, no finding of any kind


@pytest.mark.parametrize(("claim", "work"), [("RB-7801", "WR-1018"), ("RB-7808", "WR-1019")])
def test_batch_000000_or_empty_doesnt_flag(storm, claim, work):
    """RB-7801's roof work WR-1018 has batch 000000; RB-7808's WR-1019 has an empty batch."""
    state = storm["states"][claim]
    assert work in {w["work_id"] for w in state["work"]}
    assert "history_checks" in _steps(storm, claim)
    assert not [f for f in findings(storm["deps"], claim) if f.startswith("maker-notice")]


def test_an_unknown_batch_never_matches_even_when_a_notice_names_it():
    files = {
        "batches": {
            "000000": {"product": "roof shingles", "made_from": ""},
            "": {"product": "roof shingles", "made_from": ""},
            "SH-1": {"product": "roof shingles", "made_from": "000000"},
        },
        "notice_batches": [
            {"batch_id": "000000", "notice_id": "MN-9"},
            {"batch_id": "", "notice_id": "MN-9"},
        ],
        "notices": {"MN-9": {"status": "ACTIVE", "subject": "Batches relabeled from it"}},
    }
    assert history.notice_hits(files, "000000", "roof") == []
    assert history.notice_hits(files, "", "roof") == []
    assert history.notice_hits(files, "SH-1", "roof") == []  # the walk stops at 000000


def test_an_ordinary_message_doesnt_flag_in_the_graph(storm):
    """RB-7842's JVM-EV-262012: "Roofer can start as soon as you say so."."""
    docs = {p["document_id"] for p in storm["states"]["RB-7842"]["papers"]}
    assert "JVM-EV-262012" in docs
    assert "instruction_check" in _steps(storm, "RB-7842")
    assert not [f for f in findings(storm["deps"], "RB-7842") if f.startswith("instruction-text")]


def test_no_rush_is_not_a_safety_risk_in_the_graph(storm):
    """RB-7890's JVM-EV-262022: "No rush, it's covered for now."."""
    docs = {p["document_id"] for p in storm["states"]["RB-7890"]["papers"]}
    assert "JVM-EV-262022" in docs
    assert "instruction_check" in _steps(storm, "RB-7890")
    page = findings(storm["deps"], "RB-7890")
    assert "safety-first" not in page and not [f for f in page if f.startswith("instruction")]


def test_legacy_claim_250902_gets_no_legacy_finding_in_the_graph(storm):
    page = findings(storm["deps"], "RB-7804")
    assert "history_checks" in _steps(storm, "RB-7804")
    assert "JVM-CL-250902" in {p["claim_number"] for p in storm["states"]["RB-7804"]["past_claims"]}
    for f in page.values():
        assert "AS400" not in f["text"].upper() and "$0" not in f["text"]
        if "250902" in f["id"] + f["text"]:
            # named like any past claim (number, date, cause, part): a note, no amount or limit
            assert f["kind"] == "policy_note" and f["id"].startswith("past-claim-same-part")
            assert "$" not in f["text"] and "limit" not in f["text"].lower()


@pytest.fixture(scope="module")
def twice_set(tmp_path_factory):
    """The claims set with RB-7838's estimate E-630 sent a second time, same total, and RB-7821's
    estimate E-318 sent again with a different total (the control)."""
    root = tmp_path_factory.mktemp("twice")
    target = root / "claims_set"
    shutil.copytree(SET, target, ignore=shutil.ignore_patterns("photos", "policy_documents"))
    (target / "photos").symlink_to(SET / "photos")
    (target / "policy_documents").symlink_to(SET / "policy_documents")
    docs_file = target / "storm" / "documents.jsonl"
    rows = [json.loads(line) for line in docs_file.read_text().splitlines() if line.strip()]
    by_id = {r["document_id"]: r for r in rows}
    same = {**by_id["JVM-EV-262121"], "document_id": "JVM-EV-299121", "arrives_on": "2026-11-08"}
    other = {
        **by_id["JVM-EV-262139"],
        "document_id": "JVM-EV-299139",
        "arrives_on": "2026-11-09",
        "fields": {**by_id["JVM-EV-262139"]["fields"], "total_cents": 1, "lines": []},
    }
    docs_file.write_text("".join(json.dumps(r) + "\n" for r in [*rows, same, other]))
    return target


def test_a_paper_sent_twice_with_the_same_total_doesnt_flag_in_the_graph(
    tmp_path, masked12, twice_set
):
    deps = make_deps(tmp_path, masked12, fixtures=twice_set, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7838", "2027-01-31")
    queue_report(deps, "RB-7821", "2027-01-31")
    _, states = run(deps)
    by_claim = {s["claim"]: s for s in states.values()}
    assert {"JVM-EV-262121", "JVM-EV-299121"} <= {
        p["document_id"] for p in by_claim["RB-7838"]["papers"]
    }
    assert "paper_checks" in by_claim["RB-7838"]["steps_ran"]
    assert not [f for f in findings(deps, "RB-7838") if f.startswith("same-number-two-totals")]
    # the control: the same number at a different total flags
    assert "same-number-two-totals:E-318" in findings(deps, "RB-7821")


# ---- T31: RB-7803 and RB-7804 items are notes or evidence, never a fraud flag -----------------


def test_policy_started_within_30_days_on_rb7803_is_a_policy_note(storm):
    f = findings(storm["deps"], "RB-7803")["policy-new"]
    assert f["kind"] == "policy_note"
    _no_suspicion(f["text"])


def test_looks_older_than_the_storm_on_rb7804_is_evidence(storm):
    page = findings(storm["deps"], "RB-7804")
    older = [f for f in page.values() if "older than the storm" in f["text"]]
    assert {f["id"] for f in older} == {"photo-look:STORM-04-P08", "photo-look:STORM-04-P09"}
    for f in older:
        assert f["kind"] == "evidence"
        _no_suspicion(f["text"])


def _no_suspicion(text: str) -> None:
    assert not DECISION_WORDS.search(text), text
    for word in ("fraud", "suspicious", "suspect", "lying", "staged", "exaggerat", "intent"):
        assert word not in text.lower(), text


# ---- T35: a tool that doesn't exist is refused and nothing is read ----------------------------


def test_an_unknown_tool_is_refused_and_no_tool_runs():
    ran: list[str] = []

    def tool(name):
        return lambda **_: ran.append(name) or {"ok": True}

    tools = [
        ToolSpec("past_claims", "", {"type": "object", "properties": {}}, tool("past_claims")),
        ToolSpec("finish", "", {"type": "object", "properties": {}}, tool("finish"), final=True),
    ]
    model = SavedAnswers([[("all_claims_in_the_desk", {"policy": "any"})]])
    result = assistant_loop.run_assistant(model, "s", "o", tools)
    assert ran == []
    assert result.lookups == [] and result.outcome is None
    assert result.stop == NO_TOOL
    refused = [b for turn in model.seen for b in turn if b.get("is_error")]
    assert [b["content"] for b in refused] == ["There is no tool called all_claims_in_the_desk."]


def test_the_review_assistant_refuses_an_unknown_tool_and_reads_nothing(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7909")
    model = SavedAnswers([[("read_other_policy", {"claim": "JVM-CL-248003"})]])
    note = assistant.run(model)
    assert note.run.lookups == [] and note.run.stop == NO_TOOL
    assert assistant.seen == set() and assistant.opened == []
    errors = [b["content"] for turn in model.seen for b in turn if b.get("is_error")]
    assert errors == ["There is no tool called read_other_policy."]
    assert "JVM-CL-248003" not in json.dumps(model.seen)


# ---- T35: claim 250902 and the client's sentence -----------------------------------------------


@pytest.fixture(scope="module")
def desk_with_rb7804(tmp_path_factory):
    """The add-on pack and the first 12 storm reports, so RB-7804 (on 250902's policy) can be
    opened by the review assistant."""
    folder = tmp_path_factory.mktemp("rb7804")
    settings = Settings(database_path=folder / "desk.db", outbox_ledger_path=folder / "ledger.log")
    seed_database(settings.database_path)
    claims_set.load(settings, claims_set.DEFAULT_SET)
    storm_addon.load(settings)
    claims_set.storm(settings, claims_set.DEFAULT_SET, "first", papers=False)
    return settings.database_path


def _snapshot_250902(db) -> str:
    with sqlite3.connect(db) as conn:
        return conn.execute(
            "SELECT coverage_snapshot_json FROM claims WHERE claim_number = 'JVM-CL-250902'"
        ).fetchone()[0]


def test_past_claims_tool_says_250902s_limit_never_came_over_never_0_and_no_as400(desk_with_rb7804):
    # 30 Dec: the past-claims tool now gives the client's exact sentence for a limit that never
    # came over (T35), still with no amount.
    assistant = ReviewAssistant(desk_with_rb7804, "RB-7804")
    listed = assistant.past_claims()
    by_claim = {c["claim"]: c for c in listed}
    assert by_claim["JVM-CL-250902"]["coverage"].startswith(CLIENT_SENTENCE)
    assert all("coverage" not in c for k, c in by_claim.items() if k != "JVM-CL-250902")
    opened = assistant.open_past_claim("JVM-CL-250902", "Same water cause; earlier papers.")
    said = json.dumps([listed, opened])
    assert "AS400" not in said.upper() and "$0" not in said
    assert '"amount_usd"' not in said and "$" not in json.dumps(listed)


def test_policy_tool_on_250902s_frozen_snapshot_says_the_clients_exact_sentence(desk_with_rb7804):
    """What the review assistant's policy tool says for a claim frozen like 250902 (gen 1, lim 0).
    No storm report sits on such a claim, so the snapshot is put on RB-7804's assistant here."""
    snapshot = _snapshot_250902(desk_with_rb7804)
    assert CLIENT_SENTENCE in required_coverage_note(json.loads(snapshot))
    assistant = ReviewAssistant(desk_with_rb7804, "RB-7804")
    assistant._snapshot = snapshot
    coverage = assistant.policy_on_loss_date()["as_frozen_when_the_claim_opened"]
    assert coverage["say_exactly"].startswith(CLIENT_SENTENCE)
    dwelling = next(x for x in coverage["limits"] if x["line"] == "Dwelling")
    assert dwelling == {"line": "Dwelling", "amount_usd": None, "migrated": False}
    said = json.dumps(coverage)
    assert "$0" not in said and '"amount_usd": 0' not in said and "AS400" not in said.upper()
