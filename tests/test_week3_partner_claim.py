"""Week 3: an overnight partner claim says where it came from and who to ask."""

from __future__ import annotations

import json

from app.config import FIXTURES_DIR
from tests.conftest import choose_role

FIRST = json.loads(
    (FIXTURES_DIR / "fnol_v1" / "surge_wind_event.jsonl").read_text().splitlines()[0]
)


def _partner_claim(app, client) -> str:
    response = client.post(
        "/api/v1/fnol", json=FIRST, headers={"X-Bridge-Key": app.state.settings.bridge_key}
    )
    assert response.status_code in (200, 201), response.text
    return response.json()["claimNo"]


def test_partner_claim_says_it_came_through_the_partner_connection(app, client):
    claim = _partner_claim(app, client)
    choose_role(client, "eli.brooks")
    page = client.get(f"/claims/{claim}").text
    assert "The partner connection (overnight intake)" in page
    assert "not the person who reported it" in page
    assert "Send requests to the policyholder on policy JVM-HO-20481" in page
    assert "not to the partner connection" in page


def test_desk_claim_names_the_person_who_opened_it(client):
    choose_role(client, "eli.brooks")
    page = client.get("/claims/JVM-CL-260016").text
    assert "The desk, opened by Maya Chen" in page
    assert "partner connection" not in page


def test_partner_wording_never_reaches_the_note(app, client):
    claim = _partner_claim(app, client)
    choose_role(client, "eli.brooks")
    page = client.get(f"/claims/{claim}").text
    note = page.split('id="next-step-note"', 1)[1].split("</textarea>", 1)[0]
    assert "partner" not in note.lower()
