"""The worry step (30 Dec): the worries are listed from the finished note alone.

On 30 Dec, three runs of all 26 add-on files: the review notes found the repeated estimate
(RB-7909) and the window billed but not fitted (RB-7916), yet the long review left its own worries
list empty, so code had nothing to flag from (0 of 12 possible-fraud runs). Sending an empty list
back made the review stop on half the files. So a separate short step, with a fresh context and
no tool to open anything, reads the note and lists the worries; code still sets the flag.
"""

from __future__ import annotations

import json

from app.storm_pipeline.assistant_loop import SavedAnswers
from app.storm_pipeline.review_assistant import ReviewAssistant

REPEAT = "The new estimate has the same work and total as the 2025 estimate on the older claim."


def _review_then(worry_turns):
    """The review opens the 2025 claim and writes a note with no worries; then the worry step."""
    return SavedAnswers(
        [
            [("file_papers", {}), ("past_claims", {})],
            [("open_past_claim", {"reason": "Same west slope.", "claim": "JVM-CL-258001"})],
            [
                (
                    "write_note",
                    {
                        "points": [{"text": REPEAT, "sources": ["JVM-EV-270045", "JVM-CL-258001"]}],
                        "worries": [],
                        "not_known": [],
                    },
                )
            ],
            *worry_turns,
        ]
    )


def _repeat_worry(shown=("JVM-EV-270045", "JVM-CL-258001")):
    return {
        "worry": "Same work and total as the 2025 estimate.",
        "kind": "same work on an older claim",
        "shown_by": list(shown),
        "cleared_by": [],
        "how_cleared": "",
    }


def _errors(model: SavedAnswers) -> list[str]:
    return [b["content"] for turn in model.seen for b in turn if b.get("is_error")]


def test_a_note_with_no_worries_still_flags_once_the_step_lists_them(addon_db):
    model = _review_then([[("list_worries", {"worries": [_repeat_worry()]})]])
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert note.stopped is None and note.worry_step == "finished"
    assert note.flag is True
    assert note.worries[0]["kind"] == "same work on an older claim"


def test_the_step_sees_only_the_note_and_can_open_nothing(addon_db):
    seen: list[tuple[str, list[dict], set[str]]] = []

    class Watch(SavedAnswers):
        def turn(self, system, messages, tools):
            seen.append((system, messages, {t["name"] for t in tools}))
            return super().turn(system, messages, tools)

    model = Watch(_review_then([[("list_worries", {"worries": []})]]).turns)
    ReviewAssistant(addon_db, "RB-7909").run(model)
    system, messages, tools = seen[-1]
    assert tools == {"list_worries"}
    opening = json.loads(messages[0]["content"])
    assert set(opening) == {"points", "not_known", "older_claims_opened"}
    assert opening["points"][0]["text"] == REPEAT
    assert opening["older_claims_opened"] == ["JVM-CL-258001"]
    assert "Named insured" not in json.dumps(messages)


def test_a_source_the_note_doesnt_cite_is_refused(addon_db):
    model = _review_then(
        [
            [("list_worries", {"worries": [_repeat_worry(shown=["JVM-EV-270155"])]})],
            [("list_worries", {"worries": [_repeat_worry()]})],
        ]
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert any("haven't opened" in e for e in _errors(model))
    assert note.flag is True


def test_if_the_step_stops_the_notes_own_worries_and_flag_stand(addon_db):
    model = _review_then([])  # the step gets no answer
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert note.stopped is None and note.worry_step not in (None, "finished")
    assert note.flag is False and note.worries == []
    assert note.points[0]["text"] == REPEAT  # the note itself is kept whole
    assert any("list of worries couldn't be made" in u for u in note.not_known)  # adjuster told


def test_a_cleared_worry_or_a_mix_up_from_the_step_never_flags(addon_db):
    cleared = {
        **_repeat_worry(shown=["JVM-CL-258001"]),
        "cleared_by": ["JVM-EV-270045"],
        "how_cleared": "A later paper explains it.",
    }
    mix_up = {**_repeat_worry(), "kind": "paper from another job or claim"}
    model = _review_then([[("list_worries", {"worries": [cleared, mix_up]})]])
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert note.worry_step == "finished" and note.flag is False


def test_the_step_meets_the_word_rule(addon_db):
    bad = {**_repeat_worry(), "worry": "This looks like fraud."}
    model = _review_then(
        [
            [("list_worries", {"worries": [bad]})],
            [("list_worries", {"worries": [_repeat_worry()]})],
        ]
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert any("Rewrite" in e for e in _errors(model))
    assert "fraud" not in json.dumps(note.worries).lower()


def test_an_older_claim_the_note_doesnt_cite_cant_be_cited_by_the_step(addon_db):
    # Codex, 30 Dec: opened but not cited in any point is not a source the step may use.
    model = SavedAnswers(
        [
            [("file_papers", {}), ("past_claims", {})],
            [("open_past_claim", {"reason": "Same west slope.", "claim": "JVM-CL-258001"})],
            [
                (
                    "write_note",
                    {"points": [{"text": REPEAT, "sources": ["JVM-EV-270045"]}], "worries": []},
                )
            ],
            [("list_worries", {"worries": [_repeat_worry(shown=["JVM-CL-258001"])]})],
        ]
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert any("haven't opened" in e for e in _errors(model))
    assert note.flag is False and note.worry_step != "finished"
