"""Dana, 17 Dec: new caller-style questions, written before any run and never used for tuning,
run once with the settings chosen on the first 29."""

import json

from app.modernization.policy_eval import CASES, HELDOUT, load_cases, run
from app.modernization.policy_search import (
    DOCUMENT_FOLDERS,
    MEANING_NOTHING_BELOW,
    MEANING_WEAK_BELOW,
    PolicySearch,
    SnapshotEmbedder,
)


def _meaning_rows():
    search = PolicySearch(DOCUMENT_FOLDERS)
    search.embedder = SnapshotEmbedder()
    return run(search, "meaning", load_cases(HELDOUT))


def test_held_out_set_is_separate_from_the_first_29():
    first = load_cases(CASES)
    held = load_cases(HELDOUT)
    assert len(held) == 18
    assert not {c["id"] for c in first} & {c["id"] for c in held}
    assert not {c["question"].lower() for c in first} & {c["question"].lower() for c in held}
    assert json.loads(HELDOUT.read_text())["fictional"] is True


def test_cut_off_is_the_one_chosen_on_the_first_set():
    assert MEANING_WEAK_BELOW == MEANING_NOTHING_BELOW == 0.17


def test_held_out_result_matches_the_evaluation_doc():
    rows = _meaning_rows()
    assert sum(r.hit for r in rows) == 11
    misses = sorted(r.case_id for r in rows if not r.hit)
    assert misses == ["hc-03", "hc-05", "hc-09", "hc-11", "hc-12", "hc-14", "hc-16"]


def test_every_held_out_miss_says_not_sure_and_never_a_wrong_passage():
    rows = _meaning_rows()
    assert not any(r.wrong_policy for r in rows)
    for row in rows:
        if not row.hit:
            assert row.got == "no_clear_match", row
