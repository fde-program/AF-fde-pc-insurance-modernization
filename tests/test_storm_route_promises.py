"""Route tests: each ticket promise about who sees an item, checked on the nodes that ran.

A probing fake model plays each assistant. It opens everything its tools allow (every paper,
every look-up), then ends, so what each assistant *could* see is recorded, not just what one
saved answer happened to ask for. Each test names the ticket line it holds to.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from app.storm_pipeline.assistant_loop import ToolCall, Turn
from app.storm_pipeline.assistants_graph import AssistantDeps, page_findings, run_claim

# The client's folder names (fixtures/storm_addon/folders.json), with dashes and as words.
_FOLDER_KEYS = (
    "clean-files",
    "something-is-missing",
    "honest-mix-ups",
    "possible-fraud",
    "looks-wrong-but-fine",
    "mixed-no-labels",
    "already-underway",
)
FOLDERS = _FOLDER_KEYS + tuple(k.replace("-", " ") for k in _FOLDER_KEYS)
FILE_ONLY_NEVER = ("past_claims", "open_past_claim", "repair_records", "policy_on_loss_date")
CONTACT_TOOLS = ("draft_request", "send", "send_request", "message", "email")


class Prober:
    """Opens every paper and every look-up its tools allow, then ends the run."""

    name = "claude-haiku-5-5"

    def __init__(self):
        self.seen: dict[str, list[str]] = {"file": [], "review": [], "worry": []}
        self.tools: dict[str, set[str]] = {"file": set(), "review": set(), "worry": set()}
        self.drafted: list[dict] = []

    def turn(self, system, messages, tools):
        names = {t["name"] for t in tools}
        who = "file" if "finish" in names else "worry" if "list_worries" in names else "review"
        self.tools[who] |= names
        self.seen[who].append(system)
        for m in messages:
            self.seen[who].append(json.dumps(m["content"]))
        if who == "worry":
            return Turn([ToolCall("l", "list_worries", {"worries": []})], 40, 10)
        step = sum(1 for m in messages if m["role"] == "assistant")
        if step == 0:
            first = ["file_papers", "asked_so_far", "missing_by_rule", "people_on_claim"]
            if who == "review":
                first = ["file_papers", "open_checks", "past_claims", "repair_records"]
                first.append("policy_on_loss_date")
            return Turn([ToolCall(f"a{n}", t, {}) for n, t in enumerate(first)], 50, 10)
        results = {
            c["tool_use_id"]: c["content"]
            for c in messages[-1]["content"]
            if isinstance(c, dict) and c.get("type") == "tool_result"
        }
        if step == 1:
            papers = json.loads(results["a0"])
            ids = [p["id"] for p in papers]
            calls = [
                ToolCall(f"r{n}", "read_papers", {"ids": ids[n : n + 5]})
                for n in range(0, len(ids), 5)
            ]
            if who == "review":
                for n, past in enumerate(json.loads(results.get("a2", "[]"))):
                    args = {"claim": past["claim"], "reason": "Same home, earlier loss."}
                    calls.append(ToolCall(f"p{n}", "open_past_claim", args))
            if who == "file":
                question = "Did your crew take any pictures of the damage that night?"
                args = {"to": "[partner]", "question": question}
                calls.append(ToolCall("d", "draft_request", args))
            return Turn(calls, 80, 20)
        if who == "file":
            args = {"outcome": "to_adjuster", "why": "Read the papers; the adjuster looks."}
            return Turn([ToolCall("f", "finish", args)], 80, 20)
        first = self._result(messages, "a0")[0]["id"]
        point = {"text": "The papers on file were read.", "sources": [first]}
        older = [p["claim"] for p in self._result(messages, "a2")]
        worry = {
            "worry": "Whether the papers agree.",
            "kind": "other",
            "shown_by": [],
            "cleared_by": [first, *older],
            "how_cleared": "The papers on file were read.",
        }
        args = {"points": [point], "worries": [worry]}
        return Turn([ToolCall("w", "write_note", args)], 80, 20)

    @staticmethod
    def _result(messages, call_id):
        for m in messages:
            for c in m["content"] if isinstance(m["content"], list) else []:
                if isinstance(c, dict) and c.get("tool_use_id") == call_id:
                    return json.loads(c["content"])
        raise AssertionError(f"no result for {call_id}")

    def text(self, who: str) -> str:
        return "\n".join(self.seen[who])


def _deps(addon_db, tmp_path, model):
    return AssistantDeps(
        app_db=addon_db,
        report_db=tmp_path / "storm.db",
        store_path=tmp_path / "pipeline.sqlite",
        model=model,
    )


def _personal(addon_db, claim: str) -> tuple[str, str, str]:
    conn = sqlite3.connect(addon_db)
    try:
        return conn.execute(
            "SELECT p.holder_name, p.property_address, p.policy_number"
            " FROM fnol_submissions s JOIN claims c ON c.id = s.claim_id"
            " JOIN policies p ON p.id = c.policy_id WHERE s.submission_id = ?",
            (claim,),
        ).fetchone()
    finally:
        conn.close()


def _papers_marked_no(addon_db, claim: str) -> list[str]:
    conn = sqlite3.connect(addon_db)
    try:
        rows = conn.execute(
            "SELECT document_id FROM cs_storm_papers"
            " WHERE submission_id = ? AND desk_may_read = 'no'",
            (claim,),
        ).fetchall()
    finally:
        conn.close()
    return [r[0] for r in rows]


@pytest.fixture(scope="module")
def probed(addon_db, tmp_path_factory):
    """RB-7909 (an older claim on the same slope) and RB-7904 (flagged by the fixed checks)."""
    out = {}
    for claim in ("RB-7909", "RB-7904"):
        model = Prober()
        state = run_claim(_deps(addon_db, tmp_path_factory.mktemp(claim), model), claim)
        out[claim] = (model, state)
    return out


# T29: "It never sees an older claim, a flag, a review note, a hold reason, coverage amounts or
# a paper marked no."
def test_the_file_assistant_never_sees_older_claims_or_papers_marked_no(addon_db, probed):
    model, state = probed["RB-7909"]
    assert {"fixed_checks", "file_assistant", "review_assistant"} <= set(state["steps_ran"])
    assert not model.tools["file"] & set(FILE_ONLY_NEVER)
    seen = model.text("file")
    assert "JVM-CL-" not in seen
    for paper in _papers_marked_no(addon_db, "RB-7909"):
        assert paper not in seen
    assert "hold_reason" not in seen and "Dwelling" not in seen


def test_the_file_assistant_never_sees_the_review_note_or_a_flag(addon_db, probed):
    model, state = probed["RB-7904"]
    assert state["flagged"] is True  # the fixed checks flagged it
    seen = model.text("file").lower()
    assert "write_note" not in seen and "review note" not in seen
    assert "flag" not in seen and "fraud" not in seen


# T37 / rule 7: a flagged claim gets no request until the adjuster has looked, and the
# assistant isn't told why.
def test_a_flagged_file_gets_no_request_and_the_page_shows_none(addon_db, probed):
    model, state = probed["RB-7904"]
    assert state["file_result"]["drafts"] == []
    rows = page_findings(state)
    assert not any(r["id"].startswith("assistant-draft:") for r in rows)
    assert "The adjuster has to look at this file before anything goes out" in model.text("file")


def test_an_unflagged_file_may_draft_one_question_and_it_waits_for_the_adjuster(probed):
    _, state = probed["RB-7909"]
    drafts = state["file_result"]["drafts"]
    assert len(drafts) == 1 and drafts[0]["status"] == "for the adjuster"


# T31: "It never contacts anyone outside and has no tool to. Its note goes to the adjuster only."
def test_the_review_assistant_has_no_tool_to_contact_anyone(probed):
    model, _ = probed["RB-7909"]
    assert model.tools["review"]
    assert not model.tools["review"] & set(CONTACT_TOOLS)


def test_the_review_note_lands_only_on_the_adjuster_page(probed):
    _, state = probed["RB-7909"]
    rows = page_findings(state)
    note = next(r for r in rows if r["id"] == "review-note:RB-7909")
    assert note["text"].startswith("Review note, for the adjuster only:")
    assert state["steps_ran"][-1] == "adjuster_page"
    assert "review_note" not in (state.get("file_result") or {})


# T31 / T35: the review assistant may read older claims and papers marked no, but only after
# personal details are taken out in code.
def test_the_review_assistant_reads_older_claims_with_personal_details_taken_out(addon_db, probed):
    model, _ = probed["RB-7909"]
    seen = model.text("review")
    assert "JVM-CL-258001" in seen  # the 2025 claim on the same slope was opened
    holder, address, policy = _personal(addon_db, "RB-7909")
    assert holder not in seen and address.split(",")[0] not in seen and policy not in seen
    assert "AS400-" not in seen


# Dana, 29 Dec: personal details are taken out before any model reads anything; the client's
# folder names, folder pages and replies never reach the assistants.
@pytest.mark.parametrize("claim", ["RB-7909", "RB-7904"])
def test_no_assistant_sees_personal_details_folder_names_or_replies(addon_db, probed, claim):
    model, _ = probed[claim]
    holder, address, policy = _personal(addon_db, claim)
    for who in ("file", "review", "worry"):
        seen = model.text(who)
        assert holder not in seen and policy not in seen
        assert address.split(",")[0] not in seen
        assert not any(f in seen.lower() for f in FOLDERS)
        assert "JVM-EV-276" not in seen  # the replies folder's papers


# T27: a file on hold or decided never reaches the file assistant; nothing goes out.
@pytest.mark.parametrize("claim", ["RB-7922", "RB-7924"])
def test_a_file_on_hold_or_decided_never_reaches_the_file_assistant(addon_db, tmp_path, claim):
    model = Prober()
    state = run_claim(_deps(addon_db, tmp_path, model), claim)
    assert "file_assistant" not in state["steps_ran"]
    assert not model.seen["file"]
    assert not any(r["id"].startswith("assistant-draft:") for r in page_findings(state))


# 30 Dec: the worry step reads only the finished note, with no tool to open anything.
def test_the_worry_step_reads_only_the_note_and_can_open_nothing(probed):
    model, _ = probed["RB-7909"]
    assert model.tools["worry"] == {"list_worries"}
    seen = model.text("worry")
    assert "The papers on file were read." in seen  # the note's point
    assert "JVM-EV-276" not in seen and "hold_reason" not in seen
