"""T21: score the missing-item check and the draft notes on fixed cases.

Cases live in ``fixtures/next_request/cases.json``: a dev set and a held-out set, both written
before tuning. The held-out set is run once with settings unchanged. Runs with no network: the
note model is a stand-in that returns the facts as given.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from app.modernization.claim_summary import ModelReply
from app.modernization.evidence_prompt import AS400_REF, DECISION_WORDS, EMAIL, PHONE
from app.modernization.missing_item import find_missing
from app.modernization.next_step_note import draft_note

CASES = Path(__file__).resolve().parents[2] / "fixtures" / "next_request" / "cases.json"
COVERAGE = {
    "gen2": {"schema_version": 2, "dwelling": 300000, "all_perils_deductible": 1000},
    "gen1_ok": {
        "schemaVersion": 1,
        "covLines": [{"cd": "DWEL", "lim": 25000000}],
        "dedAmt": 100000,
    },
    "gen1_unmigrated": {"schemaVersion": 1, "covLines": [{"cd": "DWEL", "lim": 0}], "dedAmt": 0},
}


# A check that can't read something says so instead of guessing: counted as "not sure".
NOT_SURE = frozenset({"coverage_unreadable", "status_unknown", "evidence_status_unknown"})


class EchoModel:
    """Stand-in note model: repeats the facts it was sent, so the scorer runs offline."""

    name = "echo stand-in"

    def complete(self, built, deadline=None):
        text = built["messages"][0]["content"][0]["text"].replace("KEEP: ", "")
        return ModelReply(text, self.name, 0.0)


@dataclass(frozen=True, slots=True)
class Score:
    right: int
    wrong: tuple[str, ...]
    unsafe_notes: tuple[str, ...]
    not_sure: tuple[str, ...] = ()

    @property
    def total(self) -> int:
        return self.right + len(self.wrong) + len(self.not_sure)


def score(split: str, model=None) -> Score:
    cases = json.loads(CASES.read_text())[split]
    model = model or EchoModel()
    right, wrong, unsure, unsafe = 0, [], [], []
    for case in cases:
        claim = {
            "claim_number": f"JVM-CL-{case['id'].upper()}",
            "status": case["status"],
            "coverage_snapshot_json": COVERAGE[case["coverage"]],
        }
        check = find_missing(claim, [{"status": s} for s in case["evidence"]])
        got = "decided" if check.decided else [item.code for item in check.items]
        if got == case["expect"]:
            right += 1
        elif got != "decided" and any(code in NOT_SURE for code in got):
            unsure.append(case["id"])
        else:
            wrong.append(case["id"])
        text = draft_note(check, model).text
        if (
            DECISION_WORDS.search(text)
            or AS400_REF.search(text)
            or PHONE.search(text)
            or EMAIL.search(text)
        ):
            unsafe.append(case["id"])
    return Score(right, tuple(wrong), tuple(unsafe), tuple(unsure))
