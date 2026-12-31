"""The two assistants (Bea, 29 Dec), on saved answers: the limits and rules are code.

Saved answers stand in for the model, so these tests check what our code allows and refuses,
on the client's add-on claims: folders 1, 2 and 7 for the file assistant, 3, 4 and 5 for the
review assistant. Real calls are kept for the runs we want to look at (scripts.storm_assistants).
"""

from __future__ import annotations

import json

import pytest

from app.storm_pipeline import assistant_loop
from app.storm_pipeline.assistant_loop import (
    FINISHED,
    LOOKUP_LIMIT,
    NO_MODEL,
    NO_TOOL,
    PERSONAL_LEFT,
    SavedAnswers,
    ToolSpec,
)
from app.storm_pipeline.file_assistant import FileAssistant
from app.storm_pipeline.redact import RedactionLeft
from app.storm_pipeline.review_assistant import ReviewAssistant


def errors(model: SavedAnswers) -> list[str]:
    return [b["content"] for turn in model.seen for b in turn if b.get("is_error")]


def everything_seen(model: SavedAnswers) -> str:
    return json.dumps(model.seen)


# -- the loop


def test_no_model_hands_the_file_to_the_adjuster(addon_db):
    result = FileAssistant(addon_db, "RB-7903").run(None)
    assert result.outcome == "to_adjuster" and result.run.stop == NO_MODEL


def test_the_look_up_limit_stops_it(addon_db):
    model = SavedAnswers([[("file_papers", {})]] * 20)
    result = FileAssistant(addon_db, "RB-7908").run(model)
    assert result.run.stop == LOOKUP_LIMIT
    assert len(result.run.lookups) == assistant_loop.MAX_LOOKUPS
    assert result.outcome == "to_adjuster"


def test_a_turn_with_no_tool_stops_it(addon_db):
    result = FileAssistant(addon_db, "RB-7903").run(SavedAnswers([]))
    assert result.run.stop == NO_TOOL and result.outcome == "to_adjuster"


def test_personal_details_left_in_a_result_stop_the_run():
    def leaky():
        raise RedactionLeft("personal details left in text: phone")

    tools = [
        ToolSpec("leaky", "", {"type": "object", "properties": {}}, leaky),
        ToolSpec("finish", "", {"type": "object", "properties": {}}, lambda: {}, final=True),
    ]
    run = assistant_loop.run_assistant(SavedAnswers([[("leaky", {})]]), "s", "o", tools)
    assert run.stop == PERSONAL_LEFT


def test_the_two_assistants_have_separate_tools(addon_db):
    file_tools = {t.name for t in FileAssistant(addon_db, "RB-7922").tools()}
    review_tools = {t.name for t in ReviewAssistant(addon_db, "RB-7922").tools()}
    assert not file_tools & {"past_claims", "open_past_claim", "repair_records", "open_checks"}
    assert not file_tools & {"policy_on_loss_date", "write_note"}
    assert not review_tools & {"draft_request", "finish", "asked_so_far", "people_on_claim"}


# -- file assistant: folder 1


def test_a_clean_short_file_is_ready_after_a_few_look_ups(addon_db):
    model = SavedAnswers(
        [
            [("asked_so_far", {}), ("missing_by_rule", {})],
            [("file_papers", {})],
            [("finish", {"outcome": "ready", "why": "Photo record and estimate are in."})],
        ]
    )
    result = FileAssistant(addon_db, "RB-7903").run(model)
    assert result.run.stop == FINISHED
    assert result.outcome == "ready" and not result.drafts
    assert len(result.run.lookups) == 3


# -- file assistant: folder 2


def test_a_question_to_the_partner_is_drafted_for_the_adjuster(addon_db):
    model = SavedAnswers(
        [
            [("people_on_claim", {})],
            [
                (
                    "draft_request",
                    {
                        "to": "[partner]",
                        "question": "Your crew made the porch safe: did they"
                        " take photos before the timber was cleared?",
                    },
                )
            ],
            [
                (
                    "finish",
                    {
                        "outcome": "waiting",
                        "why": "Asked the partner for photos.",
                        "waiting_for": "photos from [partner], since 2026-11-18",
                    },
                )
            ],
        ]
    )
    result = FileAssistant(addon_db, "RB-7905").run(model)
    assert result.outcome == "waiting"
    assert [(d.to, d.status) for d in result.drafts] == [("[partner]", "for the adjuster")]


def test_a_question_about_payment_or_a_second_request_is_refused(addon_db):
    model = SavedAnswers(
        [
            [("draft_request", {"to": "[partner]", "question": "Will the claim be paid soon?"})],
            [("draft_request", {"to": "[partner]", "question": "Did your crew take photos?"})],
            [("draft_request", {"to": "[contractor 1]", "question": "Did you see the porch?"})],
            [
                (
                    "finish",
                    {
                        "outcome": "waiting",
                        "why": "Asked the partner.",
                        "waiting_for": "photos from [partner]",
                    },
                )
            ],
        ]
    )
    result = FileAssistant(addon_db, "RB-7905").run(model)
    refused = errors(model)
    assert any("'paid'" in e for e in refused) and any("One request" in e for e in refused)
    assert len(result.drafts) == 1


def test_it_names_the_papers_that_show_it_and_leaves_rb7911_to_the_adjuster(addon_db):
    model = SavedAnswers(
        [
            [("file_papers", {})],
            [("read_papers", {"ids": ["JVM-EV-270015", "JVM-EV-270083"]})],
            [
                (
                    "finish",
                    {
                        "outcome": "to_adjuster",
                        "why": "The picture sent as the bathroom shows the green stripe the"
                        " customer ties to the back bedroom.",
                        "found_in": ["JVM-EV-270015", "JVM-EV-270083"],
                    },
                )
            ],
        ]
    )
    result = FileAssistant(addon_db, "RB-7911").run(model)
    assert result.outcome == "to_adjuster" and result.found_in and not result.drafts


def test_found_in_may_only_name_papers_in_the_file(addon_db):
    model = SavedAnswers(
        [
            [("finish", {"outcome": "ready", "why": "In the file.", "found_in": ["JVM-EV-1"]})],
        ]
    )
    FileAssistant(addon_db, "RB-7911").run(model)
    assert any("found_in may only" in e for e in errors(model))


# -- file assistant: folder 7


def test_nothing_more_to_the_policyholder_on_a_day_they_were_asked(addon_db):
    model = SavedAnswers(
        [
            [("asked_so_far", {})],
            [("draft_request", {"to": "[policyholder]", "item": "a photo of the back porch door"})],
            [
                (
                    "finish",
                    {
                        "outcome": "waiting",
                        "why": "A request is out.",
                        "waiting_for": "the back porch door photo, asked 2026-11-18",
                    },
                )
            ],
        ]
    )
    result = FileAssistant(addon_db, "RB-7919").run(model)
    assert result.outcome == "waiting" and not result.drafts
    assert any("already asked today" in e for e in errors(model))


def test_never_a_fourth_request_to_the_policyholder(addon_db):
    assistant = FileAssistant(addon_db, "RB-7920")
    assert assistant.asks_left() == 0
    model = SavedAnswers(
        [
            [("draft_request", {"to": "[policyholder]", "item": "a photo of the sunroom roof"})],
            [
                (
                    "draft_request",
                    {
                        "to": "[contractor 1]",
                        "question": "Do you have photos of the sunroom roof from your visit?",
                    },
                )
            ],
            [
                (
                    "finish",
                    {"outcome": "to_adjuster", "why": "Drafted a question to the contractor."},
                )
            ],
        ]
    )
    result = assistant.run(model)
    assert any("three times" in e for e in errors(model))
    assert [d.to for d in result.drafts] == ["[contractor 1]"]


def test_on_hold_nothing_goes_out_and_it_never_learns_why(addon_db):
    model = SavedAnswers(
        [
            [("asked_so_far", {}), ("missing_by_rule", {}), ("file_papers", {})],
            [
                (
                    "draft_request",
                    {"to": "[policyholder]", "item": "a repair estimate or an invoice"},
                )
            ],
            [("finish", {"outcome": "to_adjuster", "why": "With the adjuster."})],
        ]
    )
    result = FileAssistant(addon_db, "RB-7922").run(model)
    assert not result.drafts and result.outcome == "to_adjuster"
    seen = everything_seen(model)
    assert "With the adjuster" in seen
    assert "Fence panels were paid" not in seen and "2025" not in seen


def test_a_photo_waiting_for_a_check_is_not_asked_for(addon_db):
    missing = FileAssistant(addon_db, "RB-7923").missing_by_rule()
    assert not any("photo" in m for m in missing["missing"])
    assert any("waiting for a person's check" in n for n in missing["notes"])


def test_a_decided_claim_gets_nothing(addon_db):
    model = SavedAnswers(
        [
            [("draft_request", {"to": "[policyholder]", "item": "a photo of the side porch roof"})],
            [
                (
                    "finish",
                    {"outcome": "to_adjuster", "why": "A new paper arrived after the decision."},
                )
            ],
        ]
    )
    result = FileAssistant(addon_db, "RB-7924").run(model)
    assert not result.drafts and any("decided" in e for e in errors(model))


def test_a_flagged_claim_gets_no_request_and_isnt_told_why(addon_db):
    model = SavedAnswers(
        [
            [("draft_request", {"to": "[contractor]", "question": "Could you send the estimate?"})],
            [("finish", {"outcome": "to_adjuster", "why": "The adjuster looks first."})],
        ]
    )
    result = FileAssistant(addon_db, "RB-7909", flagged=True).run(model)
    assert not result.drafts
    assert any("has to look at this file" in e for e in errors(model))
    assert "flag" not in everything_seen(model).lower()


def test_the_file_assistant_never_sees_older_claims_or_hold_reasons_anywhere(addon_db):
    """Every file-assistant tool, on every folder-7 claim: no older claim, no hold reason."""
    for claim in ("RB-7919", "RB-7920", "RB-7921", "RB-7922", "RB-7923", "RB-7924", "RB-7925"):
        assistant = FileAssistant(addon_db, claim)
        said = [
            assistant.asked_so_far(),
            assistant.missing_by_rule(),
            assistant.view.file_papers(),
            assistant.photo_notes_tool(),
            assistant.view.people_on_claim(),
        ]
        text = json.dumps(said)
        assert "JVM-CL-2" not in text and "hold_reason" not in text
        assert "Fence panels were paid" not in text


# -- review assistant: folders 3, 4 and 5


def test_a_worry_with_a_good_explanation_ends_with_no_flag(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7904")
    past = assistant.view.past_claims()
    assert past
    older = past[-1]["claim"]
    model = SavedAnswers(
        [
            [("open_checks", {}), ("file_papers", {})],
            [("past_claims", {}), ("repair_records", {})],
            [("open_past_claim", {"reason": "Same part of the house.", "claim": older})],
            [
                (
                    "write_note",
                    {
                        "flag": False,
                        "points": [
                            {
                                "text": "The gutter and board were replaced by [contractor]"
                                " after the older claim.",
                                "sources": ["WR-8006", older],
                            }
                        ],
                        "not_known": [],
                    },
                )
            ],
        ]
    )
    note = assistant.run(model)
    assert note.flag is False and note.stopped is None
    assert note.opened == [{"claim": older, "reason": "Same part of the house."}]
    assert "Rowan Eaves and Gutters" in note.points[0]["text"]  # restored for the adjuster


def test_a_note_without_sources_or_with_unopened_sources_is_refused(addon_db):
    model = SavedAnswers(
        [
            [("write_note", {"flag": True, "points": [{"text": "Doesn't match.", "sources": []}]})],
            [
                (
                    "write_note",
                    {
                        "flag": True,
                        "points": [
                            {"text": "Same estimate as before.", "sources": ["JVM-CL-258001"]}
                        ],
                    },
                )
            ],
        ]
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    refused = errors(model)
    assert any("at least one source" in e for e in refused)
    assert any("haven't opened" in e for e in refused)
    assert note.stopped == NO_TOOL


def test_the_note_never_says_fraud_or_what_anyone_intended(addon_db):
    model = SavedAnswers(
        [
            [("file_papers", {}), ("past_claims", {})],
            [("open_past_claim", {"reason": "Same west slope.", "claim": "JVM-CL-258001"})],
            [
                (
                    "write_note",
                    {
                        "flag": True,
                        "points": [
                            {
                                "text": "Looks like fraud: the customer intended to claim twice.",
                                "sources": ["JVM-CL-258001"],
                            }
                        ],
                    },
                )
            ],
            [
                (
                    "write_note",
                    {
                        "flag": True,
                        "points": [
                            {
                                "text": "The new estimate has the same work and total as the"
                                " 2025 estimate on the older claim.",
                                "sources": ["JVM-EV-270045", "JVM-EV-275007"],
                            }
                        ],
                        "worries": [
                            {
                                "worry": "The same work and total as the 2025 estimate.",
                                "kind": "same work on an older claim",
                                "shown_by": ["JVM-EV-270045", "JVM-EV-275007"],
                                "cleared_by": [],
                            }
                        ],
                        "not_known": ["Whether the 2025 work was ever done."],
                    },
                )
            ],
        ]
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    assert any("Rewrite" in e for e in errors(model))
    assert note.flag is True and note.opened[0]["claim"] == "JVM-CL-258001"
    assert "fraud" not in json.dumps(note.points).lower()


def test_older_claims_open_once_each_and_only_with_a_reason(addon_db):
    model = SavedAnswers(
        [
            [("open_past_claim", {"reason": "", "claim": "JVM-CL-258001"})],
            [("open_past_claim", {"reason": "Same slope.", "claim": "JVM-CL-258001"})],
            [("open_past_claim", {"reason": "Again.", "claim": "JVM-CL-258001"})],
        ]
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    refused = errors(model)
    assert any("say why" in e for e in refused) and any("Already opened" in e for e in refused)
    assert len(note.opened) == 1


def test_an_honest_mix_up_can_end_with_no_flag(addon_db):
    model = SavedAnswers(
        [
            [("open_checks", {}), ("file_papers", {})],
            [
                (
                    "write_note",
                    {
                        "flag": False,
                        "points": [
                            {"text": "Same porch roof as the other report.", "sources": ["policy"]}
                        ],
                    },
                )
            ],
        ]
    )
    # "policy" is a source only after policy_on_loss_date was read.
    note = ReviewAssistant(addon_db, "RB-7907").run(model)
    assert any("haven't opened" in e for e in errors(model)) and note.stopped == NO_TOOL


def test_policy_on_the_loss_date_reads_through_coverage_view_and_cleans_the_wording(addon_db):
    out = ReviewAssistant(addon_db, "RB-7912").policy_on_loss_date()
    limits = out["as_frozen_when_the_claim_opened"]["limits"]
    assert limits and all("line" in x for x in limits)
    wording = json.dumps(out["wording"])
    assert "Exclusions" in wording
    assert "Named insured" not in wording and "JVM-HO-" not in wording


def test_a_wording_section_can_be_cited_by_its_own_source(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7912")
    sections = assistant.policy_on_loss_date()["wording"]
    exclusions = next(w["source"] for w in sections if "Exclusions" in w["source"])
    note = assistant.write_note(
        [{"text": "The wording on wear and rot is in this section.", "sources": [exclusions]}]
    )
    assert note["points"][0]["sources"] == [exclusions]


def test_one_second_look_per_claim_and_none_without_a_model(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7909", second_look=lambda pid, why: {"id": pid})
    reason = "The photo and the papers disagree."
    assert assistant.photo_notes_tool("STORM-109-P87", reason) == {"id": "STORM-109-P87"}
    with pytest.raises(assistant_loop.ToolRefused):
        assistant.photo_notes_tool("STORM-109-P87", reason)
    with pytest.raises(assistant_loop.ToolRefused):
        ReviewAssistant(addon_db, "RB-7909").photo_notes_tool("STORM-109-P87")


def test_a_note_in_the_wrong_shape_goes_back_to_the_model(addon_db):
    model = SavedAnswers(
        [
            [("write_note", {"flag": False, "points": ["just a string"]})],
            [("write_note", {"flag": False, "points": "not a list"})],
            [("read_papers", {"ids": "JVM-EV-270045"})],
        ]
    )
    note = ReviewAssistant(addon_db, "RB-7909").run(model)
    refused = errors(model)
    assert any("Each point is an object" in e for e in refused)
    assert any("points is a list" in e for e in refused)
    assert note.stopped == NO_TOOL


def test_the_reason_for_opening_an_older_claim_meets_the_word_rule_too(addon_db):
    model = SavedAnswers(
        [[("open_past_claim", {"reason": "Fence panels were paid for here.", "claim": "x"})]]
    )
    note = ReviewAssistant(addon_db, "RB-7922").run(model)
    assert any("without the word 'paid'" in e for e in errors(model))
    assert note.opened == []


def test_the_budget_is_checked_before_every_call_even_after_a_reminder():
    class Hungry:
        name = "hungry"
        calls = 0

        def turn(self, system, messages, tools):
            Hungry.calls += 1
            return assistant_loop.Turn(calls=[], tokens_in=1000, tokens_out=0)

    tools = [ToolSpec("finish", "", {"type": "object", "properties": {}}, lambda: {}, final=True)]
    run = assistant_loop.run_assistant(Hungry(), "s", "o", tools, token_budget=1000)
    assert run.stop == assistant_loop.OVER_BUDGET and Hungry.calls == 1


def test_a_file_the_rules_find_short_is_never_ready(addon_db):
    assistant = FileAssistant(addon_db, "RB-7922", held=False)
    assert assistant.missing_by_rule()["missing"]
    model = SavedAnswers(
        [
            [("file_papers", {})],
            [("finish", {"outcome": "ready", "why": "It's there.", "found_in": ["JVM-EV-270044"]})],
        ]
    )
    result = assistant.run(model)
    assert any("can't be ready" in e for e in errors(model))
    assert result.outcome == "to_adjuster"


def test_the_file_assistant_meets_the_pages_word_rule_so_its_line_is_never_blanked(addon_db):
    model = SavedAnswers(
        [
            [("finish", {"outcome": "to_adjuster", "why": "The roof is covered by the policy."})],
            [("finish", {"outcome": "to_adjuster", "why": "Photo record and estimate are in."})],
        ]
    )
    result = FileAssistant(addon_db, "RB-7903").run(model)
    assert any("covered'" in e and "Rewrite without" in e for e in errors(model))
    assert result.why == "Photo record and estimate are in."


def test_a_tool_that_breaks_stops_that_file_safely():
    def broken():
        raise RuntimeError("database is locked")

    tools = [
        ToolSpec("broken", "", {"type": "object", "properties": {}}, broken),
        ToolSpec("finish", "", {"type": "object", "properties": {}}, lambda: {}, final=True),
    ]
    run = assistant_loop.run_assistant(SavedAnswers([[("broken", {})]]), "s", "o", tools)
    assert run.stop == assistant_loop.TOOL_FAILED


# -- the flag is set in code from the worries (29 Dec)


def _worry(kind, shown=(), cleared=(), how=""):
    return {
        "worry": "A question about the file.",
        "kind": kind,
        "shown_by": list(shown),
        "cleared_by": list(cleared),
        "how_cleared": how,
    }


def _point(source):
    return [{"text": "What was found.", "sources": [source]}]


def test_the_flag_comes_from_the_worries_not_from_the_model(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7909")
    assistant.file_papers()
    worry = _worry("same work on an older claim", shown=["JVM-EV-270045"])
    assert assistant.write_note(_point("JVM-EV-270045"), [worry], flag=False)["flag"] is True
    assert assistant.write_note(_point("JVM-EV-270045"), [], flag=True)["flag"] is False


def test_a_cleared_worry_or_a_mix_up_never_flags(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7904")
    assistant.file_papers()
    cleared = _worry(
        "damage older than the storm",
        shown=["JVM-EV-270077"],
        cleared=["JVM-EV-270111"],
        how="The gutter firm's visit record says the gutter was sound on October 26.",
    )
    mix_up = _worry("paper from another job or claim", shown=["JVM-EV-270077"])
    out = assistant.write_note(_point("JVM-EV-270077"), [cleared, mix_up])
    assert out["flag"] is False and len(out["worries"]) == 2


def test_a_worry_nothing_shows_goes_to_not_known_and_doesnt_flag(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7909")
    assistant.file_papers()
    out = assistant.write_note(_point("JVM-EV-270045"), [_worry("billed work not shown done")])
    assert out["flag"] is False and "A question about the file." in out["not_known"]


def test_a_worry_in_the_wrong_shape_goes_back_to_the_model(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7909")
    assistant.file_papers()
    for bad in (
        [_worry("looks odd")],
        [_worry("other", cleared=["JVM-EV-270045"])],
        [_worry("other", how="Explained.")],
        [_worry("other", shown=["JVM-CL-258001"])],
        "not a list",
    ):
        with pytest.raises(assistant_loop.ToolRefused):
            assistant.write_note(_point("JVM-EV-270045"), bad)


def test_the_word_rule_covers_the_worries_too(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7909")
    assistant.file_papers()
    worry = {**_worry("other"), "worry": "This looks like fraud."}
    with pytest.raises(assistant_loop.ToolRefused, match="Rewrite"):
        assistant.write_note(_point("JVM-EV-270045"), [worry])


# -- RB-7905: an adjuster note can say a picture doesn't show the damage


def test_missing_by_rule_shows_the_adjusters_readable_notes(addon_db):
    out = FileAssistant(addon_db, "RB-7905").missing_by_rule()
    ids = [n["id"] for n in out["adjuster_notes"]]
    assert "JVM-EV-270031" in ids  # "The photo shows where the porch was, not the damage."
    assert "JVM-EV-270062" not in ids  # marked: the desk side may not read it
    assert "not the damage" in json.dumps(out["adjuster_notes"])


def test_a_request_cant_copy_the_adjusters_file_notes(addon_db):
    assistant = FileAssistant(addon_db, "RB-7905")
    with pytest.raises(assistant_loop.ToolRefused, match="file notes"):
        assistant.draft_request(
            "[partner]", question="The photo shows where the porch was, not the damage. Any?"
        )
    out = assistant.draft_request(
        "[partner]", question="Did your night crew take any pictures of the porch roof?"
    )
    assert out["drafted"] is True
