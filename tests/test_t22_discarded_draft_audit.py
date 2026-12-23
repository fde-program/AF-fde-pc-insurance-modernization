"""T22: turning down a suggested note leaves one audit entry for Dana's auditors."""

from __future__ import annotations

import json
import sqlite3

from tests.conftest import choose_role, csrf_from

CLAIM = "JVM-CL-260015"
URL = f"/claims/{CLAIM}/next-step/discard"


def rows(app, sql, *args):
    with sqlite3.connect(app.state.repositories.database_path) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(sql, args)]


def snapshot(app):
    return (
        rows(app, "SELECT status FROM claims WHERE claim_number = ?", CLAIM),
        rows(app, "SELECT * FROM evidence ORDER BY id"),
        rows(app, "SELECT * FROM claim_events ORDER BY id"),
    )


def discard(client, who="eli.brooks", claim=CLAIM, reason="not_needed_yet", note=""):
    choose_role(client, who)
    token = csrf_from(client.get(f"/claims/{CLAIM}"))
    data = {"csrf": token, "reason": reason, "note": note}  # T23: a reason is now required
    return client.post(f"/claims/{claim}/next-step/discard", data=data)


def entries(app):
    return rows(app, "SELECT * FROM audit_log WHERE action = 'next_step.draft_discarded'")


def test_one_entry_with_who_when_claim_and_missing_items(client, app):
    response = discard(client)
    assert response.status_code == 200 and response.json() == {"recorded": True}
    (entry,) = entries(app)
    assert entry["actor_id"] == "eli.brooks"
    assert entry["entity_type"] == "claim" and entry["entity_id"] == CLAIM
    assert entry["created_at"]
    details = json.loads(entry["details_json"])
    assert details == {
        "missing_items": ["evidence_not_verified", "needs_verified_evidence"],
        "reason": "not_needed_yet",  # T23
    }


def test_no_draft_text_is_stored_and_the_claim_is_unchanged(client, app):
    before = snapshot(app)
    discard(client)
    assert snapshot(app) == before
    (entry,) = entries(app)
    assert "Claim JVM-CL-260015 (" not in entry["details_json"]
    assert "waiting to be verified" not in entry["details_json"]


def test_browser_cannot_choose_the_items_or_the_person(client, app):
    choose_role(client, "eli.brooks")
    token = csrf_from(client.get(f"/claims/{CLAIM}"))
    client.post(
        URL,
        data={
            "csrf": token,
            "reason": "other",
            "missing_items": "made_up",
            "actor_id": "priya.nair",
        },
    )
    (entry,) = entries(app)
    assert entry["actor_id"] == "eli.brooks"
    assert "made_up" not in entry["details_json"]


def test_unknown_claim_is_refused_with_the_same_words_and_nothing_recorded(client, app):
    response = discard(client, claim="JVM-CL-999999")
    assert response.status_code == 404
    assert response.json()["message"] == "That claim isn't available to you."
    assert entries(app) == []


def test_system_account_is_refused(client, app):
    from app.services.next_step_audit import Refused, record_draft_discarded

    try:
        record_draft_discarded(app.state.repositories, "fnol.bridge", CLAIM, "not_needed_yet")
    except Refused:
        pass
    else:
        raise AssertionError("a system account must be refused")
    assert entries(app) == []


def test_missing_or_wrong_csrf_is_refused(client, app):
    choose_role(client, "eli.brooks")
    assert client.post(URL, data={"csrf": "0" * 64}).status_code in (400, 403)
    assert entries(app) == []


def test_the_record_shows_on_the_system_evidence_page(client, app):
    discard(client)
    choose_role(client, "theo.martin")
    page = client.get("/system").text
    assert "next_step.draft_discarded" in page and CLAIM in page
