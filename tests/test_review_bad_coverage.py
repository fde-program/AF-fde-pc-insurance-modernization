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
]
TWO_VERIFIED = [{"status": "VERIFIED"}, {"status": "VERIFIED"}]


@pytest.mark.parametrize("raw", BAD + ["{}"])
def test_missing_item_check_says_coverage_unreadable(raw):
    check = find_missing(
        {"claim_number": "C", "status": "UNDER_REVIEW", "coverage_snapshot_json": raw}, TWO_VERIFIED
    )
    assert [item.code for item in check.items] == ["coverage_unreadable"]


@pytest.mark.parametrize("raw", BAD)
def test_claim_page_shows_instead_of_crashing(client, app, raw):
    with sqlite3.connect(app.state.repositories.database_path) as db:
        db.execute(
            "UPDATE claims SET coverage_snapshot_json = ? WHERE claim_number = 'JVM-CL-260015'",
            (raw,),
        )
    choose_role(client, "eli.brooks")
    response = client.get("/claims/JVM-CL-260015")
    assert response.status_code == 200
    assert "The coverage on file can&#39;t be read here." in response.text
    assert "$0" not in response.text
