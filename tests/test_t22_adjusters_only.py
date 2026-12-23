"""T22: only adjusters see the Next step panel, so only they can turn a draft down."""

from __future__ import annotations

import pytest

from tests.test_t22_discarded_draft_audit import discard, entries, snapshot


@pytest.mark.parametrize("who", ["maya.chen", "priya.nair", "theo.martin"])
def test_people_who_never_see_the_panel_are_refused_and_nothing_is_recorded(client, app, who):
    before = snapshot(app)
    response = discard(client, who=who)
    # They can see the claim, so they are told who can do this rather than "isn't available".
    assert response.status_code == 403
    assert response.json() == {
        "recorded": False,
        "message": "Only adjusters can turn down a draft. Nothing was recorded.",
    }
    assert entries(app) == []
    assert snapshot(app) == before


def test_an_adjuster_still_can(client, app):
    assert discard(client).json() == {"recorded": True}
    assert len(entries(app)) == 1
