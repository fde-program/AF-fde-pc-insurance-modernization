"""T31, safety first (Frank, 28 Dec): a customer who reports a risk to people and has asked
more than once goes to the top of the morning list and of the adjuster's file.

A code check on what load already worked out from the stored report and customer text (fixed
words, and how many times the customer says they have asked). It never decides anything and
never flags the customer: it is an evidence finding with one fixed line, and only that line and
the claim reference leave this check. No customer text is quoted, logged or sent to a model.
"""

from __future__ import annotations

from app.storm_pipeline.checks import finding

STEP = "instruction_check"
LINE = "customer reports a safety risk and has asked more than once"
FINDING_ID = "safety-first"


def times_asked(state: dict) -> int:
    """The most the customer says they have asked, or the number of texts that ask, if more."""
    counts = [p.get("asks", 0) for p in state.get("papers", [])]
    counts.append(state.get("report_asks", 0))
    return max(max(counts), sum(1 for n in counts if n))


def flagged(state: dict) -> bool:
    risk = state.get("report_safety") or any(p.get("safety_risk") for p in state.get("papers", []))
    return bool(risk) and times_asked(state) > 1


def check(state: dict) -> list:
    if not flagged(state):
        return []
    claim = state.get("claim", "")
    text = f"{LINE[0].upper()}{LINE[1:]}. Found by code on the stored text; nothing was decided."
    return [finding(FINDING_ID, "evidence", STEP, text, claim, state.get("evidence_version", ""))]
