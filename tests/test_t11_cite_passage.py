"""T11: every result opens the exact document and passage, for the claim's own policy only."""

from __future__ import annotations

from datetime import date

import pytest

from app.modernization import policy_search as ps
from app.modernization.chunking import Chunk, redact_policy_document
from app.modernization.policy_search import PolicySearch
from tests.conftest import choose_role, csrf_from

LOSS_260014 = date(2026, 10, 24)


@pytest.fixture(scope="module")
def search():
    return PolicySearch(ps.DOCUMENT_FOLDERS)


def test_every_citation_passage_is_really_in_its_document(search):
    for documents in search.library.values():
        for document in documents:
            clean = redact_policy_document(document.path.read_text(encoding="utf-8"))
            for chunk in search.chunks(document):
                assert chunk.doc_id == document.document_id
                assert chunk.text in clean


def test_result_carries_document_section_and_passage(search):
    hit = search.search("JVM-HO-20481", LOSS_260014, "falling branch").hits[0]
    view = search.open_passage("JVM-HO-20481", LOSS_260014, hit.document_id, hit.seq)
    assert view.document_id == "JVM-DOC-HO-20481-2026"
    assert view.passage == hit.text
    assert view.section == hit.section


def test_replaced_version_explains_why_it_is_used(search):
    view = search.open_passage("JVM-HO-20481", LOSS_260014, "JVM-DOC-HO-20481-2026", 0)
    assert view.in_force_on_loss_date
    assert view.replaced_by == "JVM-DOC-HO-20481-2026-A1"
    assert "10/28/2026" in view.replaced_reason
    later = search.open_passage("JVM-HO-20481", LOSS_260014, "JVM-DOC-HO-20481-2026-A1", 0)
    assert not later.in_force_on_loss_date


def test_cannot_open_another_policys_document(search):
    assert search.open_passage("JVM-HO-20481", LOSS_260014, "JVM-DOC-PA-18732-2026", 0) is None
    assert search.open_passage("JVM-HO-20481", LOSS_260014, "JVM-DOC-HO-20481-2026", 999) is None


def test_passage_page_highlights_and_withholds_details(client):
    choose_role(client, "eli.brooks")
    page = search_policy(client, "JVM-CL-260014", "falling branch")
    assert "/claims/JVM-CL-260014/policy/JVM-DOC-HO-20481-2026?seq=" in page
    response = client.get("/claims/JVM-CL-260014/policy/JVM-DOC-HO-20481-2026?seq=0")
    assert response.status_code == 200
    text = response.text
    assert '<mark id="passage">' in text
    assert "version in force on the loss date" in text
    assert "JVM-DOC-HO-20481-2026-A1" in text
    for detail in ("Avery", "Holloway", "Lantern Pine"):
        assert detail not in text


def test_passage_page_rejects_other_policy_and_signed_out(client):
    signed_out = client.get("/claims/JVM-CL-260014/policy/JVM-DOC-HO-20481-2026?seq=0")
    assert signed_out.status_code == 401
    choose_role(client, "eli.brooks")
    assert client.get("/claims/JVM-CL-260014/policy/JVM-DOC-PA-18732-2026").status_code == 404


def test_repeated_wording_opens_its_own_place(tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    source = next(ps.DOCUMENT_FOLDERS[0].glob("JVM-DOC-HO-20481-2026.md")).read_text()
    words = "This exact wording appears twice in the document."
    (folder / "JVM-DOC-HO-20481-2026.md").write_text(
        f"{source}\n\n### First copy\n\n{words}\n\n### Second copy\n\n{words}\n"
    )
    search = PolicySearch([folder])
    document = search.library["JVM-HO-20481"][0]
    clean = redact_policy_document(document.path.read_text(encoding="utf-8"))
    first, second = clean.find(words), clean.rfind(words)
    assert first < second
    search._chunks[document.document_id] = [
        Chunk(document.document_id, 0, "First copy", ("First copy",), words, first),
        Chunk(document.document_id, 1, "Second copy", ("Second copy",), words, second),
    ]
    view = search.open_passage("JVM-HO-20481", LOSS_260014, document.document_id, 1)
    assert view.section == "Second copy"
    assert "### Second copy" in view.before  # highlighted at the second copy, not the first


def search_policy(client, claim_number: str, question: str) -> str:
    """The policy search is a POST with the CSRF token (the question never goes in a URL)."""
    token = csrf_from(client.get(f"/claims/{claim_number}"))
    return client.post(
        f"/claims/{claim_number}/policy-search", data={"pq": question, "csrf": token}
    ).text
