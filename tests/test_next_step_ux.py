"""Next step panel leads with the action; a draft can be discarded; bad coverage is safe."""

from __future__ import annotations

import json
import sqlite3

from tests.conftest import choose_role


def page(client, claim):
    choose_role(client, "eli.brooks")
    return client.get(f"/claims/{claim}")


def test_panel_leads_with_the_next_action(client):
    text = page(client, "JVM-CL-260015").text
    assert text.index("Do this next") < text.index("What it looked at")
    assert "Ask an evidence reviewer to verify the waiting records." in text


def test_draft_can_be_discarded_without_a_form(client):
    text = page(client, "JVM-CL-260015").text
    assert 'data-discard-draft="next-step-note"' in text
    assert 'id="next-step-note-discarded" hidden role="status" tabindex="-1"' in text


def test_malformed_coverage_keeps_looked_at_list_safe(app):
    from app.modernization.next_request import _looked_at

    with sqlite3.connect(app.state.repositories.database_path) as db:
        db.execute(
            "UPDATE claims SET coverage_snapshot_json = ? WHERE claim_number = 'JVM-CL-260015'",
            (json.dumps({"schemaVersion": 2, "limits": {"dwelling": "lots"}}),),
        )
    claim = app.state.repositories.get_claim("JVM-CL-260015")
    rows = _looked_at(claim)
    assert any("can't be read" in row.detail for row in rows)
