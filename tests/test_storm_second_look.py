"""T30: the review assistant's one stronger photo look, wired (Codex, final review of #94).

A sure first look that a paper contradicts gets one Sonnet look; both answers and the reason
are kept. Fake models only; no test makes a network call.
"""

from __future__ import annotations

import hashlib
import json

import pytest

from app.storm_pipeline import assistant_loop, parts, photo_look, second_look
from app.storm_pipeline.assistant_loop import ClaimBudget, ToolCall, Turn
from app.storm_pipeline.assistants_graph import run_claim
from app.storm_pipeline.review_assistant import ReviewAssistant
from app.storm_pipeline.second_look import SecondLook
from app.storm_pipeline.store import Store
from tests.storm_support import FakeModel, answer_for
from tests.test_storm_assistants_graph import PoliteModel, deps

PHOTO = "STORM-02-P04"  # a masked copy a person has checked (the session's masked12 set)
PART = "fence"
REASON = "The first look says it shows the reported damage; the repair estimate says no fence."


def _sha(masked_dir, pid=PHOTO) -> str:
    return json.loads((masked_dir / "agent_inputs.json").read_text())[pid]


def _first_look(store, masked_dir, view="shows_reported_damage", part=PART):
    labels = {**answer_for(PHOTO), "view": view}
    store.save_look(part, photo_look.result(_sha(masked_dir), PHOTO, labels, "cheap", 1800, 40))


def _service(tmp_path, masked12, model, claim="RB-7909"):
    store = Store(tmp_path / "pipeline.sqlite")
    return store, SecondLook(store, model, masked12[0], claim, PART)


def test_a_sure_first_look_a_paper_contradicts_gets_one_stronger_look_both_kept(tmp_path, masked12):
    strong = FakeModel(
        masked12[0],
        name="fake-strong",
        answers={PHOTO: {**answer_for(PHOTO), "view": "shows_part_no_damage"}},
    )
    store, look = _service(tmp_path, masked12, strong)
    _first_look(store, masked12[0])
    got = look(PHOTO, REASON)
    assert strong.looked_at() == [PHOTO]
    assert got["first_look"]["view"] == "shows_reported_damage"
    assert got["second_look"]["view"] == "shows_part_no_damage"
    assert got["reason"] == REASON and got["agree"] is False
    assert "a person looks" in got["next"]
    saved = store.saved_second_look("RB-7909", PHOTO)
    assert saved["reason"] == REASON
    assert (
        saved["first"]["view"] == "shows_reported_damage"
        and saved["second"]["view"] == "shows_part_no_damage"
    )
    (call,) = store.calls("RB-7909")
    assert (call["step"], call["model"], call["outcome"]) == (second_look.STEP, "fake-strong", "ok")


def test_only_the_fixed_prompt_and_the_masked_copy_go(tmp_path, masked12):
    strong = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: answer_for(PHOTO)})
    store, look = _service(tmp_path, masked12, strong)
    _first_look(store, masked12[0])
    look(PHOTO, REASON)
    (sent,) = strong.calls
    assert sent["prompt"] == photo_look.prompt_for(PART)
    assert REASON not in sent["prompt"] and "RB-7909" not in sent["prompt"]
    assert hashlib.sha256(sent["image"]).hexdigest() == _sha(masked12[0])


def test_when_they_agree_the_answer_says_so(tmp_path, masked12):
    strong = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: answer_for(PHOTO)})
    store, look = _service(tmp_path, masked12, strong)
    _first_look(store, masked12[0], view=answer_for(PHOTO)["view"])
    assert look(PHOTO, REASON)["agree"] is True


def test_a_rerun_never_makes_the_call_again(tmp_path, masked12):
    strong = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: answer_for(PHOTO)})
    store, look = _service(tmp_path, masked12, strong)
    _first_look(store, masked12[0])
    first = look(PHOTO, REASON)
    again = SecondLook(store, strong, masked12[0], "RB-7909", PART)(PHOTO, "asked again")
    assert strong.looked_at() == [PHOTO]
    assert again["reason"] == REASON and again["second_look"] == first["second_look"]


def test_a_photo_with_no_checked_masked_copy_is_refused_with_no_call(tmp_path, masked12):
    strong = FakeModel(masked12[0], name="fake-strong")
    store, look = _service(tmp_path, masked12, strong)
    got = look("STORM-109-P87", REASON)  # an add-on photo: no masked copy a person checked
    assert got["second_look"] == second_look.NOT_MASKED
    assert strong.calls == [] and store.calls("RB-7909") == []


def test_no_first_look_on_file_means_nothing_to_compare_and_no_call(tmp_path, masked12):
    strong = FakeModel(masked12[0], name="fake-strong")
    store, look = _service(tmp_path, masked12, strong)
    assert look(PHOTO, REASON)["second_look"] == second_look.NO_FIRST_LOOK
    assert strong.calls == []


def test_switched_off_or_no_model_no_call(tmp_path, masked12):
    store, look = _service(tmp_path, masked12, assistant_loop.SWITCHED_OFF)
    _first_look(store, masked12[0])
    assert look(PHOTO, REASON)["second_look"] == second_look.NO_MODEL
    store, look = _service(tmp_path, masked12, None)
    assert look(PHOTO, REASON)["second_look"] == second_look.NO_MODEL


def test_a_reply_that_isnt_the_labels_goes_to_a_person_and_isnt_asked_again(tmp_path, masked12):
    strong = FakeModel(masked12[0], name="fake-strong", reply_text="It looks fine to me.")
    store, look = _service(tmp_path, masked12, strong)
    _first_look(store, masked12[0])
    assert look(PHOTO, REASON)["second_look"] == second_look.FAILED
    saved = store.saved_second_look("RB-7909", PHOTO)
    assert saved["second"] == {"failed": "discarded"}  # the outcome only, never the reply text
    assert "fine" not in json.dumps(saved)
    (call,) = store.calls("RB-7909")
    assert call["outcome"] == "discarded"
    rerun = SecondLook(store, strong, masked12[0], "RB-7909", PART)(PHOTO, REASON)
    assert rerun["second_look"] == second_look.FAILED and len(strong.calls) == 1


def test_a_failed_call_is_not_repeated_on_a_rerun(tmp_path, masked12):
    class Down:
        name = "fake-strong"
        calls = 0

        def look(self, *_):
            Down.calls += 1
            raise TimeoutError("slow")

    store, look = _service(tmp_path, masked12, Down())
    _first_look(store, masked12[0])
    assert look(PHOTO, REASON)["second_look"] == second_look.FAILED
    SecondLook(store, Down(), masked12[0], "RB-7909", PART)(PHOTO, REASON)
    assert Down.calls == 1


def test_the_stronger_look_counts_against_the_claims_cap(tmp_path, masked12):
    strong = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: answer_for(PHOTO)})
    store = Store(tmp_path / "pipeline.sqlite")
    _first_look(store, masked12[0])
    spent = ClaimBudget(cap=20_000)
    SecondLook(store, strong, masked12[0], "RB-7909", PART, spent)(PHOTO, REASON)
    assert spent.used == sum(strong.tokens) and spent.held == 0
    full = ClaimBudget(cap=1_000)  # less than the 2,000 first-call estimate
    store2 = Store(tmp_path / "other.sqlite")
    _first_look(store2, masked12[0])
    got = SecondLook(store2, strong, masked12[0], "RB-7909", PART, full)(PHOTO, REASON)
    assert got["second_look"] == second_look.OVER_CAP and full.over
    assert len(strong.calls) == 1


def test_the_review_assistant_must_say_why(addon_db):
    assistant = ReviewAssistant(addon_db, "RB-7909", second_look=lambda pid, why: {"id": pid})
    with pytest.raises(assistant_loop.ToolRefused):
        assistant.photo_notes_tool(PHOTO)
    assert assistant.second_looks == 0  # a refused ask doesn't use up the one look


class AsksForASecondLook(PoliteModel):
    """The review assistant asks for the stronger look once, then writes its note."""

    def turn(self, system, messages, tools):
        names = {t["name"] for t in tools}
        if "write_note" in names and len(messages) == 1:
            args = {"second_look_of": PHOTO, "reason": REASON}
            return Turn([ToolCall("s", "photo_notes", args)], 50, 10)
        if "write_note" in names and len(messages) == 3:
            return Turn([ToolCall("a", "file_papers", {})], 50, 10)
        return super().turn(system, [messages[0], *messages[3:]], tools)


def test_in_the_graph_the_review_assistant_gets_the_stronger_look_from_the_deps(
    addon_db, tmp_path, masked12
):
    strong = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: answer_for(PHOTO)})
    d = deps(addon_db, tmp_path, AsksForASecondLook())
    d.second_look_model = strong
    d.masked_dir = masked12[0]
    store = Store(d.store_path)
    review = ReviewAssistant(addon_db, "RB-7909")
    _first_look(store, masked12[0], part=parts.reported_part(review.part, review.reported))
    run_claim(d, "RB-7909")
    assert strong.looked_at() == [PHOTO]
    saved = store.saved_second_look("RB-7909", PHOTO)
    assert saved and saved["reason"] == REASON
    steps = [c["step"] for c in store.calls("RB-7909")]
    assert second_look.STEP in steps


def test_a_rerun_cant_spend_the_claims_one_look_on_another_photo(tmp_path, masked12):
    strong = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: answer_for(PHOTO)})
    store, look = _service(tmp_path, masked12, strong)
    _first_look(store, masked12[0])
    look(PHOTO, REASON)
    again = SecondLook(store, strong, masked12[0], "RB-7909", PART)("STORM-02-P05", REASON)
    assert again["second_look"] == second_look.ONE_A_CLAIM
    assert strong.looked_at() == [PHOTO]
