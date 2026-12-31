"""A paper that shows the mismatch never clears it (31 Dec real run, RB-7916).

On 31 Dec the worry step listed the contractor's report (one window fitted, two billed) as what
cleared the worry, though the note says the invoice "does not match" that report, so code set no
flag. A source can't both show and clear one worry; a clearing source the note cites where it
says something doesn't match gets one push-back, and the same list sent again is accepted.
"""

from __future__ import annotations

from app.storm_pipeline.assistant_loop import SavedAnswers
from app.storm_pipeline.review_assistant import WORRY_PROMPT, ReviewAssistant, says_mismatch

ESTIMATE, OLDER, REPORT = "JVM-EV-270045", "JVM-CL-258001", "JVM-EV-270155"
REPEAT = "The new estimate has the same work and total as the 2025 estimate on the older claim."


def _review_then(second_point: str, worry_turns):
    return SavedAnswers(
        [
            [("file_papers", {}), ("past_claims", {})],
            [("open_past_claim", {"reason": "Same west slope.", "claim": OLDER})],
            [("read_papers", {"ids": [REPORT]})],
            [
                (
                    "write_note",
                    {
                        "points": [
                            {"text": REPEAT, "sources": [ESTIMATE, OLDER]},
                            {"text": second_point, "sources": [REPORT]},
                        ],
                        "worries": [],
                        "not_known": [],
                    },
                )
            ],
            *worry_turns,
        ]
    )


def _worry(shown, cleared=(), how=""):
    return {
        "worry": "Same work and total as the 2025 estimate.",
        "kind": "same work on an older claim",
        "shown_by": list(shown),
        "cleared_by": list(cleared),
        "how_cleared": how,
    }


MISMATCH_POINT = "The contractor's report does not match the estimate: one window, not two."
CLEARED_WRONGLY = _worry([ESTIMATE, OLDER], [REPORT], "The contractor's report covers it.")


def _errors(model: SavedAnswers) -> list[str]:
    return [b["content"] for turn in model.seen for b in turn if b.get("is_error")]


def test_rb7916_a_mismatching_paper_named_as_clearing_is_pushed_back_then_flags(addon_db):
    fixed = _worry([ESTIMATE, OLDER, REPORT])
    model = _review_then(
        MISMATCH_POINT,
        [
            [("list_worries", {"worries": [CLEARED_WRONGLY]})],
            [("list_worries", {"worries": [fixed]})],
        ],
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert any("shown_by, not cleared_by" in e for e in _errors(model))
    assert note.worry_step == "finished"
    assert note.flag is True


def test_the_same_list_sent_again_is_accepted_so_a_real_clearing_paper_isnt_blocked(addon_db):
    model = _review_then(
        MISMATCH_POINT,
        [
            [("list_worries", {"worries": [CLEARED_WRONGLY]})],
            [("list_worries", {"worries": [CLEARED_WRONGLY]})],
        ],
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert sum("shown_by, not cleared_by" in e for e in _errors(model)) == 1  # once only
    assert note.worry_step == "finished"
    assert note.flag is False
    assert note.worries[0]["cleared_by"] == [REPORT]


def test_a_source_that_both_shows_and_clears_a_worry_is_refused(addon_db):
    both = _worry([ESTIMATE, REPORT], [REPORT], "It explains it.")
    model = _review_then(
        "The contractor's report is dated after the storm.",
        [
            [("list_worries", {"worries": [both]})],
            [("list_worries", {"worries": [_worry([ESTIMATE, OLDER])]})],
        ],
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert any("can't both show a worry and clear it" in e for e in _errors(model))
    assert note.flag is True


def test_a_clearing_paper_from_a_point_with_no_mismatch_is_not_pushed_back(addon_db):
    model = _review_then(
        "The contractor's report and the estimate do not conflict; the report explains the date.",
        [[("list_worries", {"worries": [CLEARED_WRONGLY]})]],
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert _errors(model) == []
    assert note.worry_step == "finished" and note.flag is False


def test_what_counts_as_saying_something_doesnt_match():
    for text in (
        "The invoice does not match that report.",
        "The photo doesn't match the home on file.",
        "The two totals did not match.",
        "The report contradicts the invoice.",
        "This conflicts with the work log.",
        "The roof differs from the 2024 photo.",
    ):
        assert says_mismatch(text), text
    for text in (
        "The two papers do not conflict.",
        "Both bill $1,180.00 and match each other.",
        "The amounts match.",
        "The report does not contradict the estimate.",
        "The invoice doesn't conflict with the work log.",
        "There is no mismatch between the totals.",
        "The report does not show a mismatch.",
        "The roof never differs from the 2024 photo.",
    ):
        assert not says_mismatch(text), text
    assert says_mismatch("The log does not conflict with it, but the invoice does not match.")


def test_the_step_is_told_a_mismatching_paper_is_never_a_clearing_one():
    assert "never in cleared_by" in WORRY_PROMPT


def test_the_main_review_cant_name_one_source_as_showing_and_clearing_either(addon_db):
    both = _worry([ESTIMATE, OLDER], [ESTIMATE], "It explains it.")
    point = {"text": REPEAT, "sources": [ESTIMATE, OLDER]}
    model = SavedAnswers(
        [
            [("file_papers", {}), ("past_claims", {})],
            [("open_past_claim", {"reason": "Same west slope.", "claim": OLDER})],
            [("write_note", {"points": [point], "worries": [both], "not_known": []})],
            [("write_note", {"points": [point], "worries": [_worry([ESTIMATE, OLDER])]})],
            [("list_worries", {"worries": [_worry([ESTIMATE, OLDER])]})],
        ]
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert any("can't both show a worry and clear it" in e for e in _errors(model))
    assert note.stopped is None and note.flag is True
