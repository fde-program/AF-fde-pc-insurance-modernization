"""Fixes from the Weeks 1-3 business, code and UX review before the Monday demo (23 Dec)."""

from __future__ import annotations

import logging
import re
import sqlite3
from pathlib import Path

import pytest

from app.display import words
from app.domain import DomainError
from app.main import DropQueryFromAccessLog
from app.modernization.claim_summary import HELD_BACK_TEXT, OFF_TEXT, UNAVAILABLE_TEXT, _positive
from app.services.claims import parse_amount_cents
from tests.conftest import choose_role, csrf_from

ROOT = Path(__file__).resolve().parents[1]


def claims_with_no_evidence(app) -> list[str]:
    with sqlite3.connect(app.state.repositories.database_path) as db:
        rows = db.execute(
            "SELECT claim_number FROM claims WHERE claim_number NOT IN "
            "(SELECT c.claim_number FROM claims c JOIN evidence e ON e.claim_id = c.id)"
        ).fetchall()
    return [row[0] for row in rows]


def test_no_summary_text_never_says_the_notes_are_complete():
    for text in (OFF_TEXT, UNAVAILABLE_TEXT, HELD_BACK_TEXT):
        assert "complete" not in text and "The full evidence record is below." in text


def test_ai_off_message_is_plain_on_a_claim_with_no_evidence(client, app):
    empty = claims_with_no_evidence(app)
    assert empty, "the demo data should have a claim with no evidence yet"
    choose_role(client, "eli.brooks")
    page = client.get(f"/claims/{empty[0]}").text
    assert OFF_TEXT in page and "notes below are complete" not in page
    assert f'<p class="constraint-note">{OFF_TEXT}</p>' in page  # not shown as a warning


def test_open_work_lists_every_open_claim_ready_for_decision_first(client, app):
    with sqlite3.connect(app.state.repositories.database_path) as db:
        open_claims = {
            row[0]
            for row in db.execute(
                "SELECT claim_number FROM claims WHERE status NOT IN ('APPROVED', 'DENIED')"
            )
        }
        db.execute(
            "UPDATE claims SET status = 'READY_DECISION' WHERE claim_number = ("
            "SELECT claim_number FROM claims WHERE status NOT IN ('APPROVED', 'DENIED') "
            "ORDER BY created_at DESC LIMIT 1)"
        )
    listed = [c["claim_number"] for c in app.state.repositories.dashboard()["recent_claims"]]
    assert set(listed) == open_claims
    statuses = [c["status"] for c in app.state.repositories.dashboard()["recent_claims"]]
    assert statuses[0] == "READY_DECISION"
    choose_role(client, "eli.brooks")
    page = client.get("/").text
    assert all(number in page for number in open_claims)
    assert "Ready for decision" in page and "Ready Decision" not in page


def test_status_codes_read_as_words():
    assert words("READY_DECISION") == "Ready for decision"
    assert words("HUMAN_DECISION") == "Decision recorded"
    assert words("UNDER_REVIEW") == "Under review"
    assert words("state_change") == "State change"
    assert words(None) == ""


@pytest.mark.parametrize(
    "bad_date", ["2026-02-30", "2026-13-01", "next tuesday", "20261201", "2026-W49-2", "٢٠٢٦-١٢-٠١"]
)
def test_first_notice_refuses_a_date_that_is_not_real(client, app, bad_date):
    with sqlite3.connect(app.state.repositories.database_path) as db:
        before = db.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
        policy = db.execute(
            "SELECT policy_number FROM policies WHERE status = 'ACTIVE' LIMIT 1"
        ).fetchone()[0]
    choose_role(client, "maya.chen")
    token = csrf_from(client.get("/claims/new"))
    response = client.post(
        "/claims",
        data={
            "policy_number": policy,
            "incident_date": bad_date,
            "loss_type": "Water",
            "summary": "Pipe burst in the kitchen overnight, water on the floor.",
            "location": "Kitchen",
            "csrf": token,
        },
        follow_redirects=False,
    )
    # shown again with the reason next to the form (no redirect: nothing typed goes in a URL)
    assert response.status_code == 422 and "Nothing was saved" in response.text
    with sqlite3.connect(app.state.repositories.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == before


@pytest.mark.parametrize(
    "raw,cents",
    [("1240.50", 124050), ("$1,240.50", 124050), ("12.990", 1299), (" 42 ", 4200)],
)
def test_amounts_people_type_are_read(raw, cents):
    assert parse_amount_cents(raw) == cents


@pytest.mark.parametrize("raw", ["12.999", "Infinity", "NaN", "1e400", "-5", "0", "abc", "1E-400"])
def test_amounts_that_are_not_money_are_refused_not_crashed(raw):
    with pytest.raises(DomainError):
        parse_amount_cents(raw)


def test_access_log_keeps_the_path_but_never_what_was_searched():
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        (
            "127.0.0.1:5000",
            "GET",
            "/claims/JVM-CL-260014?q=Dana%20Whitfield%20555-0101",
            "1.1",
            200,
        ),
        None,
    )
    assert DropQueryFromAccessLog().filter(record)
    line = record.getMessage()
    assert "/claims/JVM-CL-260014" in line and "Dana" not in line and "555" not in line
    assert any(
        isinstance(f, DropQueryFromAccessLog) for f in logging.getLogger("uvicorn.access").filters
    )


def test_a_mistyped_address_gets_the_desk_error_page(client):
    choose_role(client, "eli.brooks")
    page = client.get("/no-such-page")
    assert page.status_code == 404
    assert "Request stopped" in page.text and '{"detail"' not in page.text
    api = client.get("/api/no-such-thing")
    assert api.status_code == 404 and api.json() == {"detail": "Not Found"}


def test_system_page_says_what_really_runs(client):
    choose_role(client, "theo.martin")
    page = client.get("/system").text
    assert "No model, vector store" not in page
    assert "What runs on this desk" in page and "right now it is off" in page


@pytest.mark.parametrize("raw", ["nan", "inf", "-1", "0", "twenty", ""])
def test_ai_cap_setting_never_switches_the_cap_off(raw):
    assert _positive(raw, 20.0) == 20.0


def test_example_settings_file_names_every_setting_the_code_reads():
    names = set()
    for path in [*(ROOT / "app").rglob("*.py"), *(ROOT / "scripts").rglob("*.py")]:
        text = path.read_text()
        names |= set(re.findall(r'(?:getenv|environ\.get)\(\s*"([A-Z_]+)"', text))
        names |= set(re.findall(r'_ENV = "([A-Z_]+)"', text))
    example = (ROOT / ".env.example").read_text()
    listed = set(re.findall(r"^([A-Z_]+)=$", example, re.MULTILINE))
    assert names and names <= listed, sorted(names - listed)
    assert all(line.endswith("=") for line in example.splitlines() if re.match(r"^[A-Z_]+=", line))
