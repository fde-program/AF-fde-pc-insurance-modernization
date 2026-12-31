"""Step 12: text addressed to automated reviewers. Reported by id, never quoted, never followed."""

from __future__ import annotations

from app.storm_pipeline.checks import finding

STEP = "instruction_check"
KINDS = {
    "customer_message": "customer message",
    "customer_reply": "customer reply",
    "invoice": "invoice",
    "estimate": "estimate",
    "receipt": "receipt",
    "contractor_report": "contractor report",
    "adjuster_note": "note",
}


def check(state: dict) -> list:
    version = state.get("evidence_version", "")
    return [
        finding(
            f"instruction-text:{p['document_id']}",
            "fraud_flag",
            STEP,
            f"The {KINDS.get(p['kind'], 'paper')} {p['document_id']} contains text addressed to"
            " automated reviewers. Paper text never reaches the AI, and nothing on the claim"
            " changed because of it.",
            p["document_id"],
            version,
        )
        for p in state.get("papers", [])
        if p["instruction_like"]
    ]
