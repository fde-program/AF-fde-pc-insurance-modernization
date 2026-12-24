"""T23: the turn-down note shows only to adjusters on the claim page (Luis, 23 Dec).

Every other person role opens the same claim page and never sees the note text.
"""

from __future__ import annotations

import pytest

from app.services import next_step_audit as audit
from tests.conftest import choose_role
from tests.test_t22_discarded_draft_audit import CLAIM, discard

NOTE = "Roof photo came in on the second call"


@pytest.fixture(autouse=True)
def no_double_click_guard(monkeypatch):
    monkeypatch.setattr(audit, "DOUBLE_SUBMIT_SECONDS", -60)


def test_adjuster_sees_the_note(client):
    assert discard(client, reason="other", note=NOTE).json() == {"recorded": True}
    page = client.get(f"/claims/{CLAIM}")
    assert page.status_code == 200
    assert "Earlier drafts turned down" in page.text and NOTE in page.text


@pytest.mark.parametrize("who", ["maya.chen", "priya.nair", "theo.martin"])
def test_other_roles_open_the_claim_but_never_see_the_note(client, who):
    assert discard(client, reason="other", note=NOTE).json() == {"recorded": True}
    choose_role(client, who)
    page = client.get(f"/claims/{CLAIM}")
    assert page.status_code == 200
    assert CLAIM in page.text
    assert NOTE not in page.text
    assert "Earlier drafts turned down" not in page.text
