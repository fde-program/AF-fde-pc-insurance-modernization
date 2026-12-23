"""Week 3 review: coverage that can't be read never crashes the claim page or the checks."""

from __future__ import annotations

import json
import sqlite3

import pytest

from app.modernization.missing_item import find_missing
from tests.conftest import choose_role

BAD = [
    "null",
    "[]",
    '"x"',
    json.dumps({"schema_version": 3}),
    json.dumps({"schemaVersion": 1, "covLines": [1]}),
    # true/false are not amounts (Python counts them as integers): never shown as $0
    json.dumps({"schemaVersion": 1, "covLines": [{"cd": "DWEL", "lim": True}]}),
    json.dumps({"schema_version": 2, "dwelling": False}),
]
TWO_VERIFIED = [{"status": "VERIFIED"}, {"status": "VERIFIED"}]


@pytest.mark.parametrize("raw", BAD + ["{}"])
def test_missing_item_check_says_coverage_unreadable(raw):
    check = find_missing(
        {"claim_number": "C", "status": "UNDER_REVIEW", "coverage_snapshot_json": raw}, TWO_VERIFIED
    )
    assert [item.code for item in check.items] == ["coverage_unreadable"]


@pytest.mark.parametrize("who", ["eli.brooks", "maya.chen", "priya.nair", "theo.martin"])
@pytest.mark.parametrize("raw", BAD)
def test_claim_page_shows_instead_of_crashing(client, app, raw, who):
    with sqlite3.connect(app.state.repositories.database_path) as db:
        db.execute(
            "UPDATE claims SET coverage_snapshot_json = ? WHERE claim_number = 'JVM-CL-260015'",
            (raw,),
        )
    choose_role(client, who)
    response = client.get("/claims/JVM-CL-260015")
    assert response.status_code == 200
    # The warning in the coverage block itself (literal template text), for every role.
    assert (
        "The coverage on file can't be read here. Check the policy record by hand" in response.text
    )
    assert "$0" not in response.text


def test_a_stale_form_token_is_not_called_a_role_problem(client):
    """Review, 23 Dec: only a page the role can't open says "isn't open to your role"."""
    choose_role(client, "eli.brooks")
    response = client.post(
        "/claims/JVM-CL-260015/next-step/discard", data={"csrf": "0" * 64, "reason": "other"}
    )
    assert response.status_code == 403
    assert "isn't open to your role" not in response.text
    assert "Choose another role" not in response.text
    choose_role(client, "maya.chen")
    page = client.get("/system")
    assert page.status_code == 403 and "This page isn't open to your role" in page.text
