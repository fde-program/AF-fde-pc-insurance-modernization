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
    """More than once means a text says so outright (the largest count it gives), or two or
    more separate texts each name the risk. A plain question never counts."""
    papers = state.get("papers", [])
    said = max([p.get("asks", 0) for p in papers] + [state.get("report_asks", 0)])
    risk_texts = sum(1 for p in papers if p.get("safety_risk"))
    risk_texts += 1 if state.get("report_safety") else 0
    return max(said, risk_texts)


def flagged(state: dict) -> bool:
    risk = state.get("report_safety") or any(p.get("safety_risk") for p in state.get("papers", []))
    return bool(risk) and times_asked(state) > 1


def check(state: dict) -> list:
    if not flagged(state):
        return []
    claim = state.get("claim", "")
    text = f"{LINE[0].upper()}{LINE[1:]}. Found by code on the stored text; nothing was decided."
    return [finding(FINDING_ID, "evidence", STEP, text, claim, state.get("evidence_version", ""))]
