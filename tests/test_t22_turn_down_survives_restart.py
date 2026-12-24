"""T22/T23: a turn-down is kept when the desk restarts (Dana, 23 Dec: "nothing was lost").

The first app records the turn-down. A second app is then built on the same database file,
as happens after a restart, and the entry, its reason and the note are all still there.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.next_step_audit import reason_counts
from tests.conftest import choose_role
from tests.test_t22_discarded_draft_audit import CLAIM, discard, entries, rows, snapshot

NOTE = "Asked for the roof photo again"


def test_turn_down_is_still_there_after_a_restart(client, app):
    before = snapshot(app)
    assert discard(client, reason="already_sent", note=NOTE).json() == {"recorded": True}
    (entry,) = entries(app)

    restarted = create_app(
        Settings(
            database_path=app.state.repositories.database_path,
            session_secret="test-only-secret",  # noqa: S106
            environment_name="test",
            seed_on_start=True,  # the default; it must not wipe what was recorded
        )
    )
    with TestClient(restarted) as again:
        assert entries(restarted) == [entry]
        assert json.loads(entry["details_json"])["reason"] == "already_sent"
        assert [n["note"] for n in rows(restarted, "SELECT note FROM discard_notes")] == [NOTE]
        assert snapshot(restarted) == before  # the claim itself is still unchanged
        assert (
            dict(reason_counts(restarted.state.repositories))["The customer already sent it"] == 1
        )

        choose_role(again, "eli.brooks")
        assert NOTE in again.get(f"/claims/{CLAIM}").text
        choose_role(again, "theo.martin")
        system = again.get("/system").text
        assert 'The customer already sent it</td><td data-label="Count">1<' in system
