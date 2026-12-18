"""Gareth's Friday ask: show what goes wrong for claim 260014 if document versions are ignored.

Policy JVM-HO-20481 was amended on 10/28/2026 (Coverage A $420,000 -> $435,000). Claim 260014's
loss was on 10/24/2026, so only the original version applies.
"""

from datetime import date

import pytest

import app.modernization.policy_search as ps
from app.modernization.policy_library import document_in_force
from app.modernization.policy_search import PolicySearch

LOSS_260014 = date(2026, 10, 24)
QUESTION = "how much is the house itself insured for"
ORIGINAL = "JVM-DOC-HO-20481-2026"
AMENDMENT = "JVM-DOC-HO-20481-2026-A1"


@pytest.fixture(scope="module")
def search():
    return PolicySearch(ps.DOCUMENT_FOLDERS)


def test_newest_version_would_show_the_wrong_dwelling_limit(search):
    documents = search.library["JVM-HO-20481"]
    newest = max(documents, key=lambda d: d.effective)
    in_force = document_in_force(documents, LOSS_260014)
    assert newest.document_id == AMENDMENT
    assert in_force.document_id == ORIGINAL
    newest_text = " ".join(c.text for c in search.chunks(newest))
    in_force_text = " ".join(c.text for c in search.chunks(in_force))
    assert "$435,000" in newest_text and "$435,000" not in in_force_text
    assert "$420,000" in in_force_text


@pytest.mark.skipif(not ps.SNAPSHOT_VECTORS.exists(), reason="vector snapshot not built yet")
def test_pooling_both_versions_mixes_two_limits_but_the_desk_does_not():
    search = PolicySearch(ps.DOCUMENT_FOLDERS, ps.SnapshotEmbedder())
    chunks = [c for d in search.library["JVM-HO-20481"] for c in search.chunks(d)]
    scores = search._meaning_scores(QUESTION, chunks)
    top = [c for _, c in sorted(zip(scores, chunks, strict=True), key=lambda p: -p[0])[:5]]
    assert {c.doc_id for c in top} == {ORIGINAL, AMENDMENT}  # two versions, two answers
    assert any("$420,000" in c.text for c in top)
    assert any("$435,000" in c.text for c in top)  # the adjuster would see two limits

    newest = search.search("JVM-HO-20481", date(2026, 10, 28), QUESTION)  # amendment's own date
    assert newest.document_id == AMENDMENT
    assert any("$435,000" in h.text for h in newest.hits)

    result = search.search("JVM-HO-20481", LOSS_260014, QUESTION)
    assert result.document_id == ORIGINAL
    assert {h.document_id for h in result.hits} == {ORIGINAL}
    assert any("$420,000" in h.text for h in result.hits)
    assert not any("$435,000" in h.text for h in result.hits)
