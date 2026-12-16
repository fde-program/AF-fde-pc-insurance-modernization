"""T12 results, pinned: the cut-offs and the chosen mode, run offline on the committed snapshot."""

import pytest

import app.modernization.policy_search as ps
from app.modernization import policy_eval as pe
from app.modernization.policy_search import PolicySearch

pytestmark = pytest.mark.skipif(
    not ps.SNAPSHOT_VECTORS.exists(), reason="vector snapshot not built yet"
)


@pytest.fixture(scope="module")
def search():
    return PolicySearch(ps.DOCUMENT_FOLDERS, ps.SnapshotEmbedder())


def test_meaning_finds_at_least_26_of_29(search):
    rows = pe.run(search, "meaning")
    assert sum(r.hit for r in rows) >= 26
    assert not any(r.wrong_policy for r in rows)


def test_meaning_beats_keyword_hybrid_and_rrf(search):
    found = {m: sum(r.hit for r in pe.run(search, m)) for m in ("meaning", "hybrid", "rrf")}
    keyword = sum(r.hit for r in pe.run(PolicySearch(ps.DOCUMENT_FOLDERS), "keyword"))
    assert found["meaning"] >= max(found["hybrid"], found["rrf"]) > keyword


def test_off_topic_questions_show_no_passage(search):
    rows = {r.case_id: r for r in pe.run(search, "meaning")}
    for case in pe.load_cases():
        if case.get("status") == "nothing":
            assert rows[case["id"]].hit, case["id"]


def test_exact_coverage_term_still_lands(search):
    rows = {r.case_id: r for r in pe.run(search, "meaning")}
    assert rows["ps-29"].hit  # Jo: exact terms like "Coverage B" must still land


def test_desk_defaults_to_meaning_when_vectors_exist():
    assert PolicySearch(ps.DOCUMENT_FOLDERS, ps.SnapshotEmbedder()).mode == "meaning"
    assert PolicySearch(ps.DOCUMENT_FOLDERS).mode == "keyword"
