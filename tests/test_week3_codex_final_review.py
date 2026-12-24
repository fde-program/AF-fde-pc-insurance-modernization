"""The platform Codex final review of PR #77 (24 Dec): two fixes.

1. T15: AI wording that adds a fact, or says an open step is done, is held back.
2. T16: the claim-status date comes only from events that changed the status.
"""

import json

import pytest

from app.modernization.missing_item import NOT_MIGRATED_DWELLING, find_missing
from app.modernization.next_request import _looked_at
from app.modernization.next_step_note import REASON_HELD_BACK, draft_note
from tests.test_t15_next_step_note import GEN1, FakeModel, gap


@pytest.mark.parametrize(
    "made_up",
    [
        "Claim JVM-CL-260015: The police report confirms arson.",
        "Claim JVM-CL-260015: All evidence has been verified.",
        "Claim JVM-CL-260015: The record has been verified.",
        "Claim JVM-CL-260015: The evidence is complete.",
        "Claim JVM-CL-260015: Everything is ready for a decision review.",
        "Claim JVM-CL-260015: No evidence is missing, and all evidence has been verified.",
        "Claim JVM-CL-260015: 1 record is waiting, not yet. The evidence has been verified.",
        "Claim JVM-CL-260015: The record is not missing; it has been verified.",
    ],
)
def test_ai_wording_that_adds_a_fact_falls_back_to_the_template(made_up):
    draft = draft_note(gap(), FakeModel(made_up))
    assert draft.source == "template" and draft.reason == REASON_HELD_BACK
    assert made_up not in draft.text
    assert "1 evidence record is waiting to be verified." in draft.text


@pytest.mark.parametrize(
    "flipped",
    [
        "Claim JVM-CL-260015: 1 record is not waiting.",
        "Claim JVM-CL-260015: The old system never had the record.",
        "Claim JVM-CL-260015: The dwelling limit is shown. No record is waiting to be verified.",
    ],
)
def test_a_negation_can_only_repeat_a_fact_sentence(flipped):
    check = gap(coverage=GEN1)
    draft = draft_note(check, FakeModel(NOT_MIGRATED_DWELLING + " " + flipped))
    assert draft.source == "template" and draft.reason == REASON_HELD_BACK


def test_the_client_sentence_with_never_and_cant_still_passes():
    draft = draft_note(gap(coverage=GEN1), FakeModel(NOT_MIGRATED_DWELLING + " Ask underwriting."))
    assert draft.source == "ai"


def test_plain_rewording_of_the_facts_is_still_used():
    good = "Claim JVM-CL-260015: 1 record is still waiting. Please ask a reviewer to verify it."
    draft = draft_note(gap(), FakeModel(good))
    assert draft.source == "ai" and draft.text.startswith(good)


def test_the_facts_own_not_done_sentence_still_passes():
    check = gap(evidence=())
    draft = draft_note(check, FakeModel("No usable evidence has been added yet."))
    assert draft.source == "ai"


def _claim(events):
    snapshot = json.dumps({"schema_version": 2, "dwelling": 300000})
    claim = {
        "claim_number": "JVM-CL-260015",
        "status": "EVIDENCE_REQUIRED",
        "created_at": "2026-12-01T09:00:00Z",
        "coverage_snapshot": snapshot,
        "coverage_snapshot_json": snapshot,
        "evidence": [],
        "events": events,
    }
    find_missing(claim, [])  # the claim shape the real reader gives
    return claim


def test_status_date_ignores_evidence_events():
    events = [
        {"created_at": "2026-12-01T09:00:00Z", "to_status": "SUBMITTED"},
        {"created_at": "2026-12-02T10:00:00Z", "to_status": "EVIDENCE_REQUIRED"},
        {"created_at": "2026-12-05T11:00:00Z", "to_status": None},  # evidence added
        {"created_at": "2026-12-06T12:00:00Z", "to_status": None},  # evidence reviewed
    ]
    status_row = _looked_at(_claim(events))[0]
    assert status_row.kind == "Claim status"
    assert status_row.date == "2026-12-02T10:00:00Z"


def test_status_date_falls_back_to_the_open_date():
    events = [{"created_at": "2026-12-05T11:00:00Z", "to_status": None}]
    assert _looked_at(_claim(events))[0].date == "2026-12-01T09:00:00Z"
