"""Codex review: unknown status keeps the page up; the underwriting request names every item."""

from __future__ import annotations

import re
import sqlite3

from tests.conftest import choose_role


def uw_request(text):
    return re.search(r'<textarea id="uw-request"[^>]*>(.*?)</textarea>', text, re.S).group(1)


def test_unknown_status_shows_page_with_manual_check(client, app):
    with sqlite3.connect(app.state.repositories.database_path) as db:
        db.execute("UPDATE claims SET status = 'ODD' WHERE claim_number = 'JVM-CL-260015'")
    choose_role(client, "eli.brooks")
    response = client.get("/claims/JVM-CL-260015")
    assert response.status_code == 200
    assert "Odd" in response.text


def test_request_names_limit_and_deductible(client):
    choose_role(client, "eli.brooks")
    request = uw_request(client.get("/claims/JVM-CL-250902").text)
    assert "dwelling limit" in request.lower()
    assert "deductible" in request.lower()
    assert "limitother" not in request
