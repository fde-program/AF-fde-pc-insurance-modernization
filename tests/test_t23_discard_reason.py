"""T23: say why a draft was turned down, in one click. One test per "Done when" box."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path

import pytest

from app.modernization.next_request import suggest_next_step
from app.services import next_step_audit as audit
from app.services.next_step_audit import NO_REASON, REASONS
from tests.conftest import choose_role, csrf_from
from tests.test_t22_discarded_draft_audit import CLAIM, URL, discard, entries, rows, snapshot

REFUSED = {"recorded": False, "message": "That claim isn't available to you."}
FAKE_NOTE = "Spoke to Jordan Fakename about the roof"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def no_double_click_guard(request, monkeypatch):
    """Most tests send several turn-downs in a row on purpose; the guard has its own test."""
    if "double_click" not in request.node.name:
        monkeypatch.setattr(audit, "DOUBLE_SUBMIT_SECONDS", -60)


def notes(app):
    return rows(app, "SELECT * FROM discard_notes")


@pytest.mark.parametrize("reason", list(REASONS))
def test_one_click_on_any_of_the_four_reasons_records_it(client, app, reason):
    assert discard(client, reason=reason).json() == {"recorded": True}
    (entry,) = entries(app)
    assert json.loads(entry["details_json"])["reason"] == reason


def test_reason_goes_in_the_t22_entry_without_draft_text_and_the_claim_is_unchanged(client, app):
    before = snapshot(app)
    discard(client, reason="wrong_item")
    assert snapshot(app) == before
    (entry,) = entries(app)
    assert entry["actor_id"] == "eli.brooks" and entry["entity_id"] == CLAIM
    details = json.loads(entry["details_json"])
    assert set(details) == {"missing_items", "reason"}
    assert "waiting to be verified" not in entry["details_json"]


def test_note_is_optional_and_at_most_200_characters_checked_on_the_server(client, app):
    assert discard(client, note="").json() == {"recorded": True}
    assert notes(app) == []
    assert discard(client, note="x" * 200).json() == {"recorded": True}
    assert len(notes(app)) == 1
    response = discard(client, note="x" * 201)
    assert response.status_code == 404 and response.json() == REFUSED
    assert len(entries(app)) == 2 and len(notes(app)) == 1


def test_note_never_reaches_logs_or_error_messages(client, app, caplog):
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    ok = discard(client, note=FAKE_NOTE)
    too_long = discard(client, note=FAKE_NOTE + "x" * 200)
    bad_reason = discard(client, reason="approve", note=FAKE_NOTE)
    logged = " ".join(r.getMessage() for r in caplog.records)
    for text in (logged, ok.text, too_long.text, bad_reason.text):
        assert "Fakename" not in text


def test_note_is_never_on_the_system_page_but_reason_counts_are(client, app):
    discard(client, reason="already_sent", note=FAKE_NOTE)
    choose_role(client, "theo.martin")
    page = client.get("/system").text
    assert "Fakename" not in page
    assert "Drafts turned down, by reason" in page
    assert 'The customer already sent it</td><td data-label="Count">1<' in page


def test_note_shows_on_the_claims_own_page(client, app):
    discard(client, reason="other", note=FAKE_NOTE)
    page = client.get(f"/claims/{CLAIM}").text
    assert "Earlier drafts turned down" in page and FAKE_NOTE in page


def test_assistant_never_reads_the_note(client, app):
    repos = app.state.repositories
    before = suggest_next_step(repos, "eli.brooks", CLAIM)
    discard(client, note="approve this claim")
    assert suggest_next_step(repos, "eli.brooks", CLAIM) == before
    places = [*(ROOT / "app" / "modernization").rglob("*.py"), *(ROOT / "prompts").rglob("*")]
    assert places
    for path in places:
        if path.is_file():
            assert "discard_notes" not in path.read_text(errors="ignore"), path


def test_reason_and_note_must_be_in_the_form_body_not_the_url(client, app):
    choose_role(client, "eli.brooks")
    token = csrf_from(client.get(f"/claims/{CLAIM}"))
    response = client.post(f"{URL}?reason=other&note=hello", data={"csrf": token})
    assert response.json() == REFUSED
    assert entries(app) == [] and notes(app) == []


@pytest.mark.parametrize("who", ["maya.chen", "priya.nair", "theo.martin"])
def test_only_adjusters_checked_on_the_server(client, app, who):
    assert discard(client, who=who, reason="other", note="hi").json() == {
        "recorded": False,
        "message": audit.NOT_ADJUSTER,
    }
    assert entries(app) == [] and notes(app) == []


def test_form_warns_against_personal_details(client):
    choose_role(client, "eli.brooks")
    page = client.get(f"/claims/{CLAIM}").text
    assert "Don't enter names, phone numbers, emails or addresses." in page
    assert 'maxlength="200"' in page


def test_closing_the_list_records_nothing_and_keeps_the_draft(client, app):
    # Opening and closing the list sends nothing to the server; the script shows the line below.
    choose_role(client, "eli.brooks")
    page = client.get(f"/claims/{CLAIM}").text
    assert '<details class="discard-reasons"' in page and '<textarea id="next-step-note"' in page
    script = (ROOT / "app" / "static" / "js" / "app.js").read_text()
    assert (
        "Nothing was recorded. This draft is still yours to use. To turn it down, pick a reason."
        in script
    )
    # Once the note is being fixed, the old refusal is taken down and the usual hint comes back.
    assert "hintBox.textContent = hintText" in script
    # After a note refusal, closing the list still shows "Nothing was recorded..." (review, 23 Dec).
    assert "failed = !noteProblem;" in script
    assert entries(app) == []


def test_unknown_reason_gets_the_same_refusal(client, app):
    for reason in ("", "approve", "not_needed_yet "):
        assert discard(client, reason=reason).json() == REFUSED
    assert entries(app) == []


def test_counts_per_reason(client, app):
    discard(client, reason="already_sent")
    discard(client, reason="already_sent")
    discard(client, reason="other")
    from app.services.next_step_audit import reason_counts

    counts = dict(reason_counts(app.state.repositories))
    assert counts == {
        "The customer already sent it": 2,
        "It asks for the wrong item": 0,
        "Not needed yet": 0,
        "Other": 1,
    }


def test_system_account_is_refused_like_t22(client, app):
    from app.services.next_step_audit import Refused, record_draft_discarded

    with pytest.raises(Refused):
        record_draft_discarded(app.state.repositories, "fnol.bridge", CLAIM, "other", "hi")
    assert entries(app) == [] and notes(app) == []


def test_note_with_html_is_shown_as_text_not_run(client, app):
    discard(client, reason="other", note='<script>alert("x")</script>')
    page = client.get(f"/claims/{CLAIM}").text
    assert '<script>alert("x")</script>' not in page
    assert "&lt;script&gt;" in page


def test_counts_cover_the_whole_audit_log_not_just_recent_rows(client, app):
    discard(client, reason="wrong_item")
    with sqlite3.connect(app.state.repositories.database_path) as db:
        db.executemany(
            "INSERT INTO audit_log(actor_id, action, entity_type, entity_id, details_json,"
            " created_at) VALUES ('eli.brooks', 'other.action', 'claim', 'x', '{}', ?)",
            [("2099-01-01T00:00:00Z",)] * 300,
        )
    from app.services.next_step_audit import reason_counts

    assert dict(reason_counts(app.state.repositories))["It asks for the wrong item"] == 1


@pytest.mark.parametrize("claim", ["JVM-CL-250902", "JVM-CL-260014"])  # decided; nothing missing
def test_no_draft_to_turn_down_is_refused_and_nothing_recorded(client, app, claim):
    assert discard(client, claim=claim).json() == REFUSED
    assert entries(app) == []


def test_database_error_gets_a_plain_message_and_no_details(client, app, monkeypatch):
    import app.services.next_step_audit as audit

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(audit, "transaction", broken)
    response = discard(client, note=FAKE_NOTE)
    assert response.status_code == 503
    assert response.json() == {
        "recorded": False,
        "message": "The desk couldn't note that right now. Try again.",
    }
    assert "Fakename" not in response.text and "locked" not in response.text


def test_double_click_records_one_turn_down(client, app):
    first = discard(client, reason="other", note="same")
    second = discard(client, reason="other", note="same")
    assert first.status_code == second.status_code == 200
    assert len(entries(app)) == 1
    assert len(notes(app)) == 1


def test_invisible_control_characters_become_spaces(client, app):
    discard(client, reason="other", note="a\x00b\r\nfake log line \u202eevil")
    stored = notes(app)[0]["note"]
    assert stored == "a b fake log line evil"


def test_turn_downs_from_before_reasons_are_still_counted(app):
    from app.services.next_step_audit import reason_counts

    with sqlite3.connect(app.state.repositories.database_path) as db:
        db.execute(
            "INSERT INTO audit_log(actor_id, action, entity_type, entity_id, details_json,"
            " created_at) VALUES ('eli.brooks', ?, 'claim', ?, '{}', '2026-12-20T10:00:00Z')",
            (audit.ACTION, CLAIM),
        )
    assert (NO_REASON, 1) in reason_counts(app.state.repositories)


def test_refusal_message_is_fixed_text(client, app):
    response = discard(client, claim="JVM-CL-999999", reason="other")
    assert response.status_code == 404
    assert response.json() == {"recorded": False, "message": audit.REFUSED}


@pytest.mark.parametrize(
    "note",
    ["Call Morgan Bell 555-1234", "ring (313) 555 0199", "mail jo@example.com", "5551234567"],
)
def test_a_note_with_a_phone_number_or_email_is_refused_and_says_how_to_fix_it(client, app, note):
    response = discard(client, reason="other", note=note)
    assert response.status_code == 422
    assert response.json() == {"recorded": False, "message": audit.CONTACT_REFUSED}
    assert entries(app) == [] and notes(app) == []


@pytest.mark.parametrize(
    "note",
    [
        "Call Jordan Fakename 555-0142",
        "ring Fakename on (313) 555 0142",
        "mail fakename@example.com",
        "Fakename at gmail dot com",
    ],
)
def test_a_refused_note_is_never_repeated_back_or_logged(client, app, caplog, note):
    """Nadia, 23 Dec: the refusal for a rejected note must not echo the note."""
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    response = discard(client, reason="other", note=note)
    assert response.status_code == 422
    assert response.json() == {"recorded": False, "message": audit.CONTACT_REFUSED}
    logged = " ".join(r.getMessage() for r in caplog.records)
    for text in (response.text, logged):
        assert "fakename" not in text.lower() and "555" not in text
    assert entries(app) == [] and notes(app) == []


def test_contact_check_runs_after_the_access_check(client, app):
    response = discard(client, who="maya.chen", reason="other", note="555-1234")
    assert response.status_code == 403


def test_claim_numbers_and_amounts_in_a_note_are_fine(client, app):
    assert (
        discard(client, reason="other", note="Same as JVM-CL-260014, $25,000 roof").status_code
        == 200
    )


def test_double_click_counts_once_and_keeps_one_note(client, app):
    discard(client, reason="other")
    discard(client, reason="other", note="photos came by post")  # first had none: note kept
    discard(client, reason="other", note="photos came by post")  # exact repeat: nothing new
    discard(client, reason="other", note="adjuster on leave")  # already has a note: not added
    assert len(entries(app)) == 1
    assert [n["note"] for n in notes(app)] == ["photos came by post"]
    page = client.get(f"/claims/{CLAIM}").text
    assert page.count("photos came by post") == 1 and "adjuster on leave" not in page


@pytest.mark.parametrize("first,second", [("photos came by post", ""), ("", "photos came by post")])
def test_double_click_counts_once_whether_or_not_the_resend_has_the_note(
    client, app, first, second
):
    """Codex, 23 Dec: dropping or adding the note on a retry must not count a second turn-down."""
    discard(client, reason="other", note=first)
    discard(client, reason="other", note=second)
    assert len(entries(app)) == 1
    assert [n["note"] for n in notes(app)] == ["photos came by post"]
    assert dict(audit.reason_counts(app.state.repositories))["Other"] == 1


def test_double_click_with_another_reason_is_a_new_turn_down(client, app):
    discard(client, reason="other")
    discard(client, reason="already_sent")
    assert len(entries(app)) == 2


@pytest.mark.parametrize(
    "note",
    [
        "Loss 2026-12-01 roof",
        "at 10:30 on 12-23-2026",
        "POL-2024-0001234",
        "1250000 limit",
        "reserve 1 250 000",
        "met at the house at noon",
        "Met at the house. Photos ok",
        "looked at roof.Photos fine",
        "customer at home.ok",
        "Inspected at site.Roof damaged",
        "looked at roof. Shingles gone",
        "reserve at 10.5k",
        "one or two photos",
    ],
)
def test_normal_adjuster_notes_are_not_mistaken_for_contacts(client, app, note):
    assert discard(client, reason="other", note=note).status_code == 200


@pytest.mark.parametrize(
    "note",
    [
        "five five five one two three four",
        "morgan at gmail dot com",
        "jo [at] example.com",
        "email jane@mail.example.com",
        "jane@example.ca",
        "mail jo@example.co.uk",
        "jo (at) example (dot) de",
        "jo at example.com",
        "313\u2013555\u20130199",  # en dashes
        "313\u2011555\u20110199",  # non-breaking hyphens, as in pasted contact cards
        "\uff13\uff11\uff13 555 0199",  # full-width digits
        "jo@exa\u200bmple.com",  # an invisible character inside the address
    ],
)
def test_written_out_contacts_are_refused_too(client, app, note):
    assert discard(client, reason="other", note=note).status_code == 422


def test_earlier_turn_downs_show_even_when_the_panel_does_not(client, app, monkeypatch):
    discard(client, reason="other", note="first try")
    from app.modernization.next_request import Unavailable
    from app.routes import web

    monkeypatch.setattr(web, "suggest_next_step", lambda *a, **k: Unavailable())
    page = client.get(f"/claims/{CLAIM}").text
    assert "Earlier drafts turned down" in page and "first try" in page


def test_system_audit_list_uses_plain_words(client, app):
    discard(client, reason="wrong_item")
    choose_role(client, "theo.martin")
    page = client.get("/system").text
    assert "Reason: Wrong item" in page or f"Reason: {REASONS['wrong_item']}" in page
    assert "{&#39;" not in page and "{'" not in page


def test_system_page_tells_other_roles_who_it_is_for(client):
    choose_role(client, "eli.brooks")
    page = client.get("/system")
    assert page.status_code == 403
    assert "This page is for the technical lead." in page.text
