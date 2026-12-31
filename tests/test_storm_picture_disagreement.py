"""Bea, 30 Dec (RB-7911): when the adjuster's note says a picture is missing but the customer
later wrote about that same part, nobody is asked for a photo and the file goes to the adjuster."""

from __future__ import annotations

from app.storm_pipeline.assistant_loop import SavedAnswers
from app.storm_pipeline.file_assistant import FileAssistant

ADDON = [f"RB-79{n:02d}" for n in range(1, 27)]


def errors(model: SavedAnswers) -> list[str]:
    return [b["content"] for turn in model.seen for b in turn if b.get("is_error")]


def test_rb7911_pairs_the_adjusters_note_with_the_customers_later_message(addon_db):
    clash = FileAssistant(addon_db, "RB-7911").picture_disagreement()
    assert clash == {"adjuster_note": "JVM-EV-270046", "customer_messages": ["JVM-EV-270083"]}


def test_only_rb7911_of_the_26_add_on_files_has_the_disagreement(addon_db):
    found = [sid for sid in ADDON if FileAssistant(addon_db, sid).picture_disagreement()]
    assert found == ["RB-7911"]


def test_rb7911_the_policyholder_is_not_asked_for_a_bedroom_photo(addon_db):
    model = SavedAnswers(
        [
            [("draft_request", {"to": "[policyholder]", "item": "a photo of the back bedroom"})],
            [
                (
                    "finish",
                    {
                        "outcome": "to_adjuster",
                        "why": "The note says no picture is named for the back bedroom; the"
                        " customer's message describes its green stripe, which the picture"
                        " sent as the bathroom shows.",
                        "found_in": ["JVM-EV-270015", "JVM-EV-270083"],
                    },
                )
            ],
        ]
    )
    result = FileAssistant(addon_db, "RB-7911").run(model)
    assert any("adjuster's call: ask nobody" in e for e in errors(model))
    assert not result.drafts
    assert result.outcome == "to_adjuster"
    assert result.found_in == ["JVM-EV-270015", "JVM-EV-270083"]


def test_rb7911_cannot_finish_ready(addon_db):
    model = SavedAnswers(
        [
            [("finish", {"outcome": "ready", "why": "The bathroom picture shows it."})],
            [("finish", {"outcome": "to_adjuster", "why": "For the adjuster to compare."})],
        ]
    )
    result = FileAssistant(addon_db, "RB-7911").run(model)
    assert any("That's the adjuster's call" in e for e in errors(model))
    assert result.outcome == "to_adjuster"


def test_a_repair_paper_can_still_be_asked_for_on_rb7911(addon_db):
    fa = FileAssistant(addon_db, "RB-7911")
    out = fa.draft_request("[policyholder]", item="a repair estimate or an invoice")
    assert out["drafted"] and fa.drafts[0].item == "a repair estimate or an invoice"


def test_a_note_without_a_date_or_without_a_missing_picture_pairs_nothing(addon_db):
    fa = FileAssistant(addon_db, "RB-7911")
    message = {"id": "M1", "kind": "customer_message", "arrived": "2026-11-05"}
    fa.view.read_papers = lambda ids: [{"id": "M1", "text": "The back bedroom is drying out."}]
    for note in (
        {"id": "N1", "on": None, "text": "None of the pictures is named for it."},
        {"id": "N2", "on": "2026-11-03", "text": "No rain since. The picture is fine."},
    ):
        fa.adjuster_notes = lambda papers, note=note: [note]
        assert fa.picture_disagreement([message]) is None


def test_a_one_word_part_is_matched_as_a_whole_word(addon_db):
    fa = FileAssistant(addon_db, "RB-7911")
    fa.part = "Cellar"
    fa.adjuster_notes = lambda papers: [
        {"id": "N1", "on": "2026-11-03", "text": "No picture of the cellar yet."}
    ]
    message = {"id": "M1", "kind": "customer_message", "arrived": "2026-11-05"}
    fa.view.read_papers = lambda ids: [{"id": "M1", "text": "The cellar is still wet."}]
    assert fa.picture_disagreement([message]) == {
        "adjuster_note": "N1",
        "customer_messages": ["M1"],
    }
    fa.view.read_papers = lambda ids: [{"id": "M1", "text": "The saltcellar broke."}]
    assert fa.picture_disagreement([message]) is None


def test_one_naming_word_of_a_longer_part_is_enough(addon_db):
    fa = FileAssistant(addon_db, "RB-7911")
    fa.adjuster_notes = lambda papers: [
        {"id": "N1", "on": "2026-11-03", "text": "None of the pictures is named for it."}
    ]
    message = {"id": "M1", "kind": "customer_message", "arrived": "2026-11-05"}
    fa.view.read_papers = lambda ids: [{"id": "M1", "text": "The bedroom is still wet."}]
    assert fa.picture_disagreement([message])["customer_messages"] == ["M1"]
    fa.view.read_papers = lambda ids: [{"id": "M1", "text": "The window man came round."}]
    assert fa.picture_disagreement([message]) is None


def test_a_message_from_the_same_day_as_the_note_is_not_later(addon_db):
    fa = FileAssistant(addon_db, "RB-7911")
    fa.adjuster_notes = lambda papers: [
        {"id": "N1", "on": "2026-11-05", "text": "None of the pictures is named for it."}
    ]
    message = {"id": "M1", "kind": "customer_message", "arrived": "2026-11-05"}
    fa.view.read_papers = lambda ids: [
        p for p in [{"id": "M1", "text": "The back bedroom is wet."}] if p["id"] in ids
    ]
    assert fa.picture_disagreement([message]) is None


def test_a_note_saying_a_picture_is_needed_counts(addon_db):
    fa = FileAssistant(addon_db, "RB-7911")
    message = {"id": "M1", "kind": "customer_message", "arrived": "2026-11-05"}
    fa.view.read_papers = lambda ids: [{"id": "M1", "text": "The bedroom is still wet."}]
    for text in ("Missing photo of the bedroom.", "We need a picture of the bedroom."):
        fa.adjuster_notes = lambda papers, text=text: [
            {"id": "N1", "on": "2026-11-03", "text": text}
        ]
        assert fa.picture_disagreement([message])["adjuster_note"] == "N1"
