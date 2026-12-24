"""T23: more places the turn-down note must never show (review, 24 Dec)."""

from __future__ import annotations

from app.auth import COOKIE_NAME
from tests.conftest import choose_role
from tests.test_t22_discarded_draft_audit import CLAIM, discard

NOTE = "Roof photo came in on the second call"
OTHER_CLAIM = "JVM-CL-260014"


def turn_down_with_note(client):
    assert discard(client, reason="other", note=NOTE).json() == {"recorded": True}


def test_not_signed_in_gets_401_and_no_note(client):
    turn_down_with_note(client)
    client.cookies.clear()
    page = client.get(f"/claims/{CLAIM}")
    assert page.status_code == 401
    assert NOTE not in page.text


def test_system_account_cookie_gets_401_and_no_note(client):
    turn_down_with_note(client)
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, "fnol.bridge")
    page = client.get(f"/claims/{CLAIM}")
    assert page.status_code == 401
    assert NOTE not in page.text


def test_claim_json_has_no_note(client):
    turn_down_with_note(client)
    for who in ("eli.brooks", "maya.chen", "priya.nair", "theo.martin"):
        choose_role(client, who)
        response = client.get(f"/api/claims/{CLAIM}")
        assert response.status_code == 200, who
        assert NOTE not in response.text, who


def test_another_claims_page_has_no_note(client):
    turn_down_with_note(client)
    choose_role(client, "eli.brooks")
    page = client.get(f"/claims/{OTHER_CLAIM}")
    assert page.status_code == 200
    assert NOTE not in page.text
    assert "Earlier drafts turned down" not in page.text
