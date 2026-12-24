"""T18 (missing-limit alert) and T20 (calm next-step panel, readable dates) on the claim page."""

from __future__ import annotations

import re

from app.display import when
from tests.conftest import choose_role


def page(client, claim, who="eli.brooks"):
    choose_role(client, who)
    return client.get(f"/claims/{claim}").text


def test_missing_limit_alert_gives_both_next_steps(client):
    text = page(client, "JVM-CL-250902")
    assert "look up the original amount in the archived records" in text
    assert "Draft a request to underwriting" in text
    assert "nothing is sent from here" in text


def test_underwriting_request_has_no_policyholder_details(client, app):
    claim = app.state.repositories.get_claim("JVM-CL-250902")
    text = page(client, "JVM-CL-250902")
    request = re.search(r'<textarea id="uw-request"[^>]*>(.*?)</textarea>', text, re.S).group(1)
    assert claim["policy_number"] in request
    assert claim["holder_name"] not in request and claim["property_address"] not in request
    assert "$0" not in request


def test_next_step_panel_shows_gaps_note_and_what_it_read(client):
    text = page(client, "JVM-CL-260015")
    assert "Do this next" in text and "What it looked at" in text
    assert "1 evidence record is waiting to be verified." in text
    assert "Turning it down records your reason." in text


def test_panel_never_posts_anything(client):
    text = page(client, "JVM-CL-260015")
    panel = text[
        text.index('class="next-step"') : text.index("</section>", text.index('class="next-step"'))
    ]
    # the only button is Discard draft: type="button", so it can never submit anything
    assert "<form" not in panel and 'type="submit"' not in panel
    assert panel.count("<button") == panel.count('<button type="button"')


def test_decided_claim_gets_no_suggestion(client):
    assert "No next step is suggested" in page(client, "JVM-CL-250902")


def test_panel_is_for_adjusters_only(client):
    assert 'class="next-step"' not in page(client, "JVM-CL-260015", who="maya.chen")


def test_dates_are_readable_not_raw_iso(client):
    assert when("2026-12-21T15:30:00Z") == "Dec 21, 2026, 3:30 PM UTC"
    assert when("2026-10-24") == "Oct 24, 2026"
    assert when("not a date") == "not a date"
    text = page(client, "JVM-CL-260014")
    shown = re.sub(r'datetime="[^"]*"', "", text)
    assert not re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", shown)


def test_gaps_found_in_the_workflow_have_safe_defaults(tmp_path, monkeypatch):
    import sqlite3

    from app.modernization.missing_item import (
        COVERAGE_UNREADABLE,
        EVIDENCE_UNKNOWN,
        STATUS_UNKNOWN,
        find_missing,
    )
    from app.modernization.next_request import Unavailable, suggest_next_step
    from app.repositories import Repositories

    ok = {"schema_version": 2, "dwelling": 1}
    new_status = find_missing(
        {"claim_number": "X", "status": "ON_HOLD", "coverage_snapshot_json": ok}, []
    )
    assert [i.message for i in new_status.items] == [STATUS_UNKNOWN]
    odd = find_missing(
        {
            "claim_number": "X",
            "status": "UNDER_REVIEW",
            "coverage_snapshot_json": {"schema_version": 3},
        },
        [{"status": "VERIFIED"}, {"status": "VERIFIED"}, {"status": "LOST"}],
    )
    assert EVIDENCE_UNKNOWN in [i.message for i in odd.items]
    assert COVERAGE_UNREADABLE in [i.message for i in odd.items]

    repos = Repositories(tmp_path / "missing.db")

    def down(*_a, **_k):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(repos, "get_actor", down)
    assert isinstance(suggest_next_step(repos, "eli.brooks", "JVM-CL-260015"), Unavailable)


def test_malformed_coverage_json_falls_back_safely():
    from app.modernization.missing_item import COVERAGE_UNREADABLE, find_missing

    check = find_missing(
        {"claim_number": "X", "status": "UNDER_REVIEW", "coverage_snapshot_json": "{not json"},
        [{"status": "VERIFIED"}, {"status": "VERIFIED"}],
    )
    assert [i.message for i in check.items] == [COVERAGE_UNREADABLE]


def test_dates_cover_midnight_and_noon():
    assert when("2026-12-21T00:05:00Z") == "Dec 21, 2026, 12:05 AM UTC"
    assert when("2026-12-21T12:00:00+00:00") == "Dec 21, 2026, 12:00 PM UTC"
    assert when("2026-01-05") == "Jan 5, 2026"


def test_alert_uses_the_clients_exact_sentences(client):
    from app.modernization.missing_item import NOT_MIGRATED_DEDUCTIBLE, NOT_MIGRATED_DWELLING

    text = page(client, "JVM-CL-250902").replace("&#39;", "'")
    alert = text[text.index('class="missing-limit"') :]
    assert NOT_MIGRATED_DWELLING in alert and NOT_MIGRATED_DEDUCTIBLE in alert


def test_alert_shows_when_only_the_deductible_is_unmigrated(client, app):
    import json
    import sqlite3

    from app.modernization.missing_item import NOT_MIGRATED_DEDUCTIBLE

    path = app.state.settings.database_path
    snapshot = {"schemaVersion": 1, "covLines": [{"cd": "DWEL", "lim": 25000000}], "dedAmt": 0}
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE claims SET coverage_snapshot_json = ? WHERE claim_number = 'JVM-CL-260014'",
            (json.dumps(snapshot),),
        )
    text = page(client, "JVM-CL-260014").replace("&#39;", "'")
    assert 'class="missing-limit"' in text and NOT_MIGRATED_DEDUCTIBLE in text
