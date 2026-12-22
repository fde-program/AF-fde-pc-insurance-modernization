"""T15: the next-step note. Facts from T14 only, checked before showing, template fallback."""

from __future__ import annotations

import json

from app.modernization.claim_summary import (
    REASON_BUDGET,
    REASON_DOWN,
    REASON_NO_KEY,
    ModelReply,
    ModelUnavailable,
)
from app.modernization.missing_item import NOT_MIGRATED_DWELLING, find_missing
from app.modernization.next_step_note import (
    DECIDED_NOTE,
    NOTHING_MISSING_NOTE,
    REASON_HELD_BACK,
    REASON_OFF,
    draft_note,
    template_note,
)

GEN2 = json.dumps({"schema_version": 2, "dwelling": 300000})
GEN1 = json.dumps({"schemaVersion": 1, "covLines": [{"cd": "DWEL", "lim": 0}]})


def gap(status="EVIDENCE_REQUIRED", evidence=("RECEIVED",), coverage=GEN2):
    claim = {"claim_number": "JVM-CL-260015", "status": status, "coverage_snapshot_json": coverage}
    return find_missing(claim, [{"status": s} for s in evidence])


class FakeModel:
    name = "fake"

    def __init__(self, text="", fail=None, stop="end_turn"):
        self.text, self.fail, self.stop = text, fail, stop
        self.sent = None

    def complete(self, built, deadline=None):
        self.sent = built
        if self.fail:
            raise ModelUnavailable(self.fail)
        return ModelReply(self.text, self.name, 0.001, self.stop)


def test_template_lists_the_gaps_and_next_steps():
    text = template_note(gap())
    assert "1 evidence record is waiting to be verified." in text
    assert "Ask an evidence reviewer to verify the waiting records." in text


def test_good_model_wording_is_used():
    good = "Claim JVM-CL-260015 has 1 record waiting. Ask a reviewer to verify it."
    draft = draft_note(gap(), FakeModel(good))
    assert draft.source == "ai" and draft.text.startswith(good)
    assert "1 evidence record is waiting to be verified." in draft.text


def test_decision_wording_is_held_back():
    draft = draft_note(gap(), FakeModel("Approve this claim once verified."))
    assert draft.source == "template" and draft.reason == REASON_HELD_BACK


def test_invented_numbers_are_held_back():
    draft = draft_note(gap(), FakeModel("The dwelling limit is $250,000."))
    assert draft.reason == REASON_HELD_BACK


def test_private_details_are_held_back():
    draft = draft_note(gap(), FakeModel("Call the policyholder at 555-123-4567."))
    assert draft.reason == REASON_HELD_BACK


def test_client_wording_for_not_migrated_limit_must_stay_exact():
    check = gap("UNDER_REVIEW", ("VERIFIED", "VERIFIED"), GEN1)
    reworded = draft_note(check, FakeModel("The dwelling limit is missing from the old system."))
    assert reworded.source == "template" and NOT_MIGRATED_DWELLING in reworded.text
    kept = draft_note(
        check, FakeModel("JVM-CL-260015: " + NOT_MIGRATED_DWELLING + " Ask underwriting.")
    )
    assert kept.source == "ai"


def test_model_off_or_down_gives_template_with_reason():
    assert draft_note(gap(), None).reason == REASON_OFF
    budget = draft_note(gap(), FakeModel(fail="over_budget"))
    assert budget.source == "template" and budget.reason == REASON_BUDGET
    raw = draft_note(gap(), FakeModel(fail="ConfigError"))
    assert raw.reason == REASON_NO_KEY and "Error" not in raw.reason


def test_cut_off_reply_is_not_shown():
    draft = draft_note(gap(), FakeModel("Claim JVM-CL-260015 has", stop="max_tokens"))
    assert draft.source == "template"


def test_only_checklist_facts_are_sent_to_the_model():
    model = FakeModel("Ask a reviewer to verify the record.")
    draft_note(gap(), model)
    sent = json.dumps(model.sent)
    for private in ("address", "summary", "narrative", "AS400", "location"):
        assert private.lower() not in sent.lower()


def test_decided_and_complete_claims_skip_the_model():
    model = FakeModel("anything")
    assert draft_note(gap("DENIED"), model).text == DECIDED_NOTE
    assert draft_note(gap("UNDER_REVIEW", ("VERIFIED", "VERIFIED")), model).text == (
        NOTHING_MISSING_NOTE
    )
    assert model.sent is None


def test_every_gap_is_shown_even_if_the_model_drops_one():
    check = gap("UNDER_REVIEW", ("RECEIVED",), GEN1)
    draft = draft_note(check, FakeModel("JVM-CL-260015: " + NOT_MIGRATED_DWELLING))
    assert draft.source == "ai"
    for item in check.items:
        assert item.message in draft.text


def test_note_without_the_claim_number_gets_it_added():
    # Codex review: the number is ours, so a good paraphrase keeps it rather than being dropped.
    draft = draft_note(gap(), FakeModel("A record is waiting. Ask a reviewer to verify it."))
    assert draft.source == "ai"
    assert draft.text.startswith(f"Claim {gap().claim_number}:")


def test_legacy_names_people_and_addresses_are_held_back():
    for bad in (
        "JVM-CL-260015: check the AS/400 case.",
        "JVM-CL-260015: ask Mrs. Reed to send photos.",
        "JVM-CL-260015: visit the house on Maple Street.",
    ):
        assert draft_note(gap(), FakeModel(bad)).reason == REASON_HELD_BACK


def test_claim_number_digits_cannot_pass_as_a_new_number():
    draft = draft_note(gap(), FakeModel("JVM-CL-260015 has 260015 records waiting."))
    assert draft.reason == REASON_HELD_BACK


def test_unexpected_model_error_still_gives_the_template():
    class Broken(FakeModel):
        def complete(self, built, deadline=None):
            raise RuntimeError("socket closed")

    draft = draft_note(gap(), Broken())
    assert draft.source == "template" and draft.reason == REASON_DOWN
