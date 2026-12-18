"""Platform Codex review of #29: limits that never came over stay hidden on the passage page, and
a policy question never goes in a URL (so never in the access log)."""

import re

from tests.conftest import choose_role, csrf_from

CLAIM = "JVM-CL-250902"  # its dwelling limit and deductible never came over
NOTE = "The dwelling limit never came over from the old system, so it can't be shown."


def _search(client, question):
    token = csrf_from(client.get(f"/claims/{CLAIM}"))
    return client.post(f"/claims/{CLAIM}/policy-search", data={"pq": question, "csrf": token})


def test_passage_page_for_250902_never_shows_the_document_limits(client):
    choose_role(client, "eli.brooks")
    page = _search(client, "water").text
    links = re.findall(rf"/claims/{CLAIM}/policy/([A-Z0-9-]+)\?seq=(\d+)#passage", page)
    assert links
    for document_id, seq in links:
        text = client.get(f"/claims/{CLAIM}/policy/{document_id}?seq={seq}").text
        assert "$365,000" not in text and "$1,500" not in text
        assert NOTE in text.replace("&#39;", "'")


def test_limit_section_itself_cannot_be_opened_for_250902(client, app):
    choose_role(client, "eli.brooks")
    search = app.state.policy_search
    docs = search.library["JVM-HO-19307"]
    for document in docs:
        for chunk in search.chunks(document):
            if {"Coverages and limits", "Deductibles"} & set(chunk.sections):
                url = f"/claims/{CLAIM}/policy/{document.document_id}?seq={chunk.seq}"
                assert client.get(url).status_code == 404


def test_question_is_posted_not_put_in_the_url(client):
    choose_role(client, "eli.brooks")
    form = client.get(f"/claims/{CLAIM}").text
    assert f'action="/claims/{CLAIM}/policy-search" method="post"' in form
    assert "Policy wording" in _search(client, "water").text


def test_policy_search_needs_the_csrf_token(client):
    choose_role(client, "eli.brooks")
    response = client.post(f"/claims/{CLAIM}/policy-search", data={"pq": "water", "csrf": "0" * 64})
    assert response.status_code in (400, 403)


def test_a_question_in_the_url_is_ignored(client):
    choose_role(client, "eli.brooks")
    page = client.get(f"/claims/{CLAIM}", params={"pq": "water"}).text
    assert "policy-hits" not in page


def test_no_clear_match_message_only_promises_weak_passages_when_shown(app):
    from datetime import date

    search = app.state.policy_search
    result = search.search("JVM-HO-20481", date(2026, 10, 24), "what's a good pizza place")
    if result.hits:
        assert "shown as weak" in result.message and all(h.weak for h in result.hits)
    else:
        assert result.message == "No clear match in this policy."
