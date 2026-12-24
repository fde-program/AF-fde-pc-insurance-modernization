"""Codex review: an AI paraphrase without the claim number is kept, with the number added."""

from __future__ import annotations

from app.modernization.missing_item import GapCheck, MissingItem
from app.modernization.next_step_note import SYSTEM, build_request, draft_note


class Reply:
    def __init__(self, text):
        self.text, self.stop_reason, self.cost_usd, self.model = text, "end_turn", 0.0, "fake"


class Model:
    name = "fake"

    def __init__(self, text):
        self.text = text

    def complete(self, request, deadline=None):
        return Reply(self.text)


CHECK = GapCheck(
    "JVM-CL-260016",
    "EVIDENCE_REQUIRED",
    False,
    (MissingItem("no_evidence", "No usable evidence has been added yet."),),
)


def test_prompt_asks_for_the_claim_number():
    assert "Claim <number>:" in SYSTEM
    assert "JVM-CL-260016" in build_request(CHECK)["messages"][0]["content"][0]["text"]


def test_paraphrase_without_number_is_kept_with_number_added():
    note = draft_note(CHECK, Model("No usable evidence has been added yet."))
    assert note.source == "ai"
    assert note.text.startswith("Claim JVM-CL-260016:")


def test_added_number_does_not_push_a_near_limit_note_over():
    from app.modernization.next_step_note import MAX_NOTE_CHARS

    # Padding made of words from the facts, so only the length is being tested.
    text = "No usable evidence has been added yet. " + "evidence " * ((MAX_NOTE_CHARS - 40) // 9)
    assert len(text) <= MAX_NOTE_CHARS
    note = draft_note(CHECK, Model(text))
    assert note.source == "ai"


def test_a_longer_id_containing_the_number_still_gets_the_header():
    from app.modernization.next_step_note import has_claim_number

    assert not has_claim_number("See JVM-CL-2600169.", "JVM-CL-260016")
    note = draft_note(CHECK, Model("See JVM-CL-2600169. No usable evidence has been added yet."))
    assert has_claim_number(note.text, "JVM-CL-260016")
