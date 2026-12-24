"""T22/T23: a turn-down that fails part way through saves nothing (Dana, 23 Dec).

The audit entry is written first and the note second, in one transaction. Here the note's write
is made to fail after the entry is already written, and the whole turn-down must be undone.
"""

from __future__ import annotations

import sqlite3

from app.services.next_step_audit import reason_counts
from tests.conftest import choose_role
from tests.test_t22_discarded_draft_audit import CLAIM, discard, entries, rows, snapshot

NOTE = "Asked for the roof photo again"


def break_the_note_write(app):
    with sqlite3.connect(app.state.repositories.database_path) as db:
        db.execute(
            "CREATE TRIGGER fail_note BEFORE INSERT ON discard_notes"
            " BEGIN SELECT RAISE(ABORT, 'disk trouble'); END"
        )


def test_failure_after_the_entry_is_written_leaves_nothing_behind(client, app):
    before = snapshot(app)
    break_the_note_write(app)
    response = discard(client, reason="already_sent", note=NOTE)
    assert response.status_code == 503
    assert response.json() == {
        "recorded": False,
        "message": "The desk couldn't note that right now. Try again.",
    }
    assert "disk trouble" not in response.text
    assert entries(app) == []
    assert rows(app, "SELECT * FROM discard_notes") == []
    assert all(count == 0 for _, count in reason_counts(app.state.repositories))
    assert snapshot(app) == before


def test_the_draft_is_still_there_to_turn_down_after_the_failure(client, app):
    break_the_note_write(app)
    assert discard(client, reason="already_sent", note=NOTE).status_code == 503
    with sqlite3.connect(app.state.repositories.database_path) as db:
        db.execute("DROP TRIGGER fail_note")
    choose_role(client, "eli.brooks")
    assert "Earlier drafts turned down" not in client.get(f"/claims/{CLAIM}").text
    assert discard(client, reason="already_sent", note=NOTE).json() == {"recorded": True}
    assert len(entries(app)) == 1
