"""Step 16: the one write to the adjuster's page (tools/storm/report.py). Safe to repeat.

Findings keep stable ids, so a rerun (or a retry after a crash halfway) updates instead of
adding. Every text passes the Week 3 decision-word check before it is written.
"""

from __future__ import annotations

import re

from app.modernization.evidence_prompt import DECISION_WORDS
from app.storm_pipeline.tools import report

FRAUD_WORD = re.compile(r"\bfraud\w*", re.IGNORECASE)
FAILED_ID = "background-check-failed"
FAILED_TEXT = "The background check couldn't finish; look at it by hand."


def safe_text(text: str, source: str) -> str:
    """Facts only. A text with a decision word (or "fraud") is replaced, never written."""
    if DECISION_WORDS.search(text) or FRAUD_WORD.search(text):
        return f"A check wrote wording that isn't allowed on this page; see {source} by hand."
    return text


def to_report(finding: dict) -> dict:
    return {
        "id": finding["id"],
        "kind": finding["kind"],
        "step": finding["step"],
        "text": safe_text(finding["text"], finding["source"]),
        "source": finding["source"],
    }


def draft_finding(draft: dict) -> dict:
    if draft["status"] == "withdrawn":
        text = (
            f"Draft request withdrawn: the file no longer needs {draft['item']}. Nothing was sent."
        )
    else:
        text = f"Draft request for the customer, not sent (the adjuster sends it): {draft['text']}"
    return {
        "id": draft["id"],
        "kind": "evidence",
        "step": "request_draft",
        "text": text,
        "source": "request_draft",
    }


def write(claim: str, findings: list[dict], drafts: list[dict], db, hit=None) -> int:
    """Each finding is its own save, so a crash halfway leaves some written; a rerun writes all."""
    drafted = [draft_finding(d) for d in sorted(drafts, key=lambda d: d["id"])]
    rows = [to_report(f) for f in sorted(findings, key=lambda f: f["id"]) + drafted]
    for n, row in enumerate(rows, 1):
        report.save_findings(claim, [row], db=db)
        if hit is not None:
            hit(f"write_findings:{n}")
    return len(rows)


def mark_failed(claim: str, db) -> None:
    report.save_findings(
        claim,
        [
            {
                "id": FAILED_ID,
                "kind": "evidence",
                "step": "write_findings",
                "text": FAILED_TEXT,
                "source": "job runner",
            }
        ],
        db=db,
    )
