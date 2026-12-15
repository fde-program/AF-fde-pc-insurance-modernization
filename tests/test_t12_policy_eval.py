"""T12: the question set runs offline, shows misses first, and fails on any wrong policy."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.modernization import policy_eval as pe
from app.modernization import policy_search as ps
from app.modernization.policy_search import PolicyHit, PolicySearch, PolicySearchResult

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def search():
    return PolicySearch(ps.DOCUMENT_FOLDERS)


def test_question_set_has_at_least_20_cases_with_answers():
    cases = pe.load_cases()
    assert len(cases) >= 20
    for case in cases:
        assert "sections" in case or "status" in case or "withheld_sections" in case
        if "sections" in case:
            assert case["document"].startswith("JVM-DOC-")


def test_question_set_covers_the_hard_cases():
    by_id = {c["id"]: c for c in pe.load_cases()}
    statuses = {c.get("status") for c in by_id.values()}
    assert {"unknown", "no_document", "nothing"} <= statuses
    assert by_id["ps-11"]["document"] == "JVM-DOC-HO-20481-2026"  # 260014: before amendment
    assert by_id["ps-12"]["document"] == "JVM-DOC-HO-20481-2026-A1"  # after it
    assert any(c.get("claim") == "JVM-CL-250902" for c in by_id.values())
    assert any(c.get("policy") == "JVM-HO-22118" for c in by_id.values())


def test_every_expected_section_exists_in_its_document(search):
    for case in pe.load_cases():
        if "sections" not in case:
            continue
        policy = case["document"].removeprefix("JVM-DOC-").rsplit("-", 1)[0]
        if policy.count("-") > 1:  # amendments: JVM-DOC-HO-20481-2026-A1
            policy = policy.rsplit("-", 1)[0]
        documents = search.library["JVM-" + policy]
        document = next(d for d in documents if d.document_id == case["document"])
        seen = {s for c in search.chunks(document) for s in c.sections}
        assert set(case["sections"]) & seen, case["id"]


def test_contractor_cases_are_kept_as_they_were():
    data = json.loads((ROOT / "training/evaluation/rag_cases.json").read_text())
    assert [c["id"] for c in data["cases"]] == ["rag-001", "rag-002", "rag-003"]


def test_keyword_run_has_no_wrong_policy_and_lists_misses_first(search):
    rows = pe.run(search, "keyword")
    assert not any(r.wrong_policy for r in rows)
    hits = [r.hit for r in rows]
    assert hits == sorted(hits)  # every miss comes before every hit


def test_unknown_and_missing_documents_return_no_passage(search):
    rows = {r.case_id: r for r in pe.run(search, "keyword")}
    for case_id in ("ps-22", "ps-23", "ps-24"):
        assert rows[case_id].hit, case_id


def test_claim_250902_never_shows_its_limits(search):
    row = {r.case_id: r for r in pe.run(search, "keyword")}["ps-21"]
    assert row.hit


def _fake(search, hits, status=ps.OK, note=""):
    def fake_search(policy, loss, question, **_):
        return PolicySearchResult(status, "keyword", question, policy, loss, hits=hits, note=note)

    search = PolicySearch.__new__(PolicySearch)
    search.library = PolicySearch(ps.DOCUMENT_FOLDERS).library
    search.search = fake_search
    return search


def test_one_wrong_policy_fails_the_run():
    stray = PolicyHit("JVM-DOC-PA-18732-2026", 0, "Part A: Liability", "x", 0.9, False)
    case = next(c for c in pe.load_cases() if c["id"] == "ps-01")
    row = pe.run_case(_fake(None, [stray]), case, "keyword")
    assert row.wrong_policy
    assert not row.hit


def test_wrong_version_counts_as_wrong_policy():
    later = PolicyHit("JVM-DOC-HO-20481-2026-A1", 0, "Coverages and limits", "x", 0.9, False)
    case = next(c for c in pe.load_cases() if c["id"] == "ps-11")
    assert pe.run_case(_fake(None, [later]), case, "keyword").wrong_policy


def test_nothing_case_with_any_passage_is_a_miss():
    weak = PolicyHit("JVM-DOC-HO-20481-2026", 0, "Agreement", "x", 0.1, True)
    case = next(c for c in pe.load_cases() if c["id"] == "ps-26")
    assert not pe.run_case(_fake(None, [weak], ps.NO_CLEAR_MATCH), case, "keyword").hit
    assert pe.run_case(_fake(None, [], ps.NO_CLEAR_MATCH), case, "keyword").hit


needs_snapshot = pytest.mark.skipif(
    not ps.SNAPSHOT_VECTORS.exists(), reason="vector snapshot not built yet"
)


@needs_snapshot
@pytest.mark.parametrize("mode", ["meaning", "hybrid", "rrf"])
def test_meaning_and_hybrid_run_offline_with_no_wrong_policy(mode):
    search = PolicySearch(ps.DOCUMENT_FOLDERS, ps.SnapshotEmbedder())
    rows = pe.run(search, mode)
    assert all(r.got for r in rows)
    assert not any(r.wrong_policy for r in rows)
    assert pe.recall_at_5(rows) >= pe.recall_at_5(
        pe.run(PolicySearch(ps.DOCUMENT_FOLDERS), "keyword")
    )


def test_rrf_fuses_by_rank_not_by_score():
    dense = [0.9, 0.1, 0.5]
    sparse = [1.0, 40.0, 2.0]
    fused = ps.rrf_scores(dense, sparse)
    # scaling BM25 up a hundredfold changes nothing: only the order counts
    assert ps.rrf_scores(dense, [x * 100 for x in sparse]) == fused
    assert fused[0] == pytest.approx(fused[1])  # 1st + 3rd ties 3rd + 1st
    assert fused[0] == pytest.approx(1 / 61 + 1 / 63)
