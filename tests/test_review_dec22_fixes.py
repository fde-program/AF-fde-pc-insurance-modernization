"""Full review (22 Dec): actions fit the adjuster; links kept; not-found reveals nothing."""

from __future__ import annotations

from tests.conftest import choose_role


def test_adjuster_is_never_told_to_verify_evidence_themselves(client):
    choose_role(client, "eli.brooks")
    text = client.get("/claims/JVM-CL-260015").text
    assert "record a verdict" not in text
    assert "Ask an evidence reviewer to verify the waiting records." in text


def test_coverage_rows_still_open_the_coverage_on_the_page(client):
    choose_role(client, "eli.brooks")
    assert 'href="/claims/JVM-CL-260015#coverage"' in client.get("/claims/JVM-CL-260015").text


def test_unknown_claim_page_uses_the_same_words_as_a_refusal(client):
    choose_role(client, "eli.brooks")
    response = client.get("/claims/JVM-CL-999999")
    assert response.status_code == 404
    assert "That claim isn&#39;t available to you." in response.text or (
        "That claim isn't available to you." in response.text
    )
