"""Agnes, 16 December: show a later version as marked (not hidden), the effective date next to
the citation, and flag a loss date close to a version change."""

from datetime import date

import pytest

import app.modernization.policy_search as ps
from app.modernization.policy_search import PolicySearch
from tests.conftest import choose_role, csrf_from

LOSS_260014 = date(2026, 10, 24)  # four days before the 10/28/2026 amendment


@pytest.fixture(scope="module")
def search():
    return PolicySearch(ps.DOCUMENT_FOLDERS)


def test_result_names_effective_date_and_marks_the_later_version(search):
    result = search.search("JVM-HO-20481", LOSS_260014, "falling branch")
    assert result.document_id == "JVM-DOC-HO-20481-2026"
    assert result.in_force_from == date(2026, 1, 1)
    assert result.later_version == "JVM-DOC-HO-20481-2026-A1"
    assert result.later_effective == date(2026, 10, 28)
    assert {h.document_id for h in result.hits} == {"JVM-DOC-HO-20481-2026"}


def test_loss_close_to_a_version_change_is_flagged(search):
    assert search.search("JVM-HO-20481", LOSS_260014, "falling branch").near_change
    assert not search.search("JVM-HO-20481", date(2026, 3, 1), "falling branch").near_change


def test_after_the_amendment_there_is_no_later_version(search):
    result = search.search("JVM-HO-20481", date(2026, 12, 1), "falling branch")
    assert result.document_id == "JVM-DOC-HO-20481-2026-A1"
    assert result.later_version is None


def test_claim_page_shows_the_marks(client):
    choose_role(client, "eli.brooks")
    page = search_policy(client, "JVM-CL-260014", "falling branch")
    assert "(effective Jan 1, 2026)" in page
    assert "Next version on file" in page
    assert "/claims/JVM-CL-260014/policy/JVM-DOC-HO-20481-2026-A1?seq=0" in page
    assert "close to a policy version change" in page


def search_policy(client, claim_number: str, question: str) -> str:
    """The policy search is a POST with the CSRF token (the question never goes in a URL)."""
    token = csrf_from(client.get(f"/claims/{claim_number}"))
    return client.post(
        f"/claims/{claim_number}/policy-search", data={"pq": question, "csrf": token}
    ).text
