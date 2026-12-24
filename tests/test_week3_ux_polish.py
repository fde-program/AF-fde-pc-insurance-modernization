"""UX polish before the Monday demo: forms keep what was typed, only policies in force take a
first notice, policy wording reads as plain text, and no internal words on screen."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from app.display import plain
from tests.conftest import choose_role, csrf_from

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
RATIONALE = "Roof photos and the contractor estimate support this decision."


def _ready_for_decision(app, claim="JVM-CL-260014"):
    with sqlite3.connect(app.state.settings.database_path) as db:
        db.execute("UPDATE claims SET status = 'READY_DECISION' WHERE claim_number = ?", (claim,))


def test_decision_refusal_keeps_the_rationale_and_shows_the_reason_by_the_form(app, client):
    _ready_for_decision(app)
    choose_role(client, "eli.brooks")
    token = csrf_from(client.get("/claims/JVM-CL-260014"))
    response = client.post(
        "/claims/JVM-CL-260014/decision",
        data={"csrf": token, "decision": "APPROVED", "approved_amount": "", "reason": RATIONALE},
        follow_redirects=False,
    )
    assert response.status_code == 422  # shown again, not redirected: nothing goes in a URL
    assert "location" not in response.headers
    # the form's address ends in #decision-form, so the browser lands on the form, not the top
    form = response.text[response.text.index('id="decision-form"') :]
    form = form[: form.index("</form>")]
    assert RATIONALE in form
    assert 'role="alert"' in form and "settlement amount" in form
    assert 'class="notice notice--error"' not in response.text  # not at the top of the page
    with sqlite3.connect(app.state.settings.database_path) as db:
        status = db.execute(
            "SELECT status FROM claims WHERE claim_number = 'JVM-CL-260014'"
        ).fetchone()[0]
    assert status == "READY_DECISION"


def test_decision_refusal_keeps_a_typed_amount_and_deny(app, client):
    _ready_for_decision(app)
    choose_role(client, "eli.brooks")
    token = csrf_from(client.get("/claims/JVM-CL-260014"))
    response = client.post(
        "/claims/JVM-CL-260014/decision",
        data={
            "csrf": token,
            "decision": "DENIED",
            "approved_amount": "$1,240.50",
            "reason": "short",
        },
    )
    assert response.status_code == 422
    assert 'value="$1,240.50"' in response.text
    assert '<option value="DENIED" selected>' in response.text


def test_amount_hint_shows_the_format(app, client):
    _ready_for_decision(app)
    choose_role(client, "eli.brooks")
    assert "Required to approve, like 1240.50." in client.get("/claims/JVM-CL-260014").text


def test_first_notice_refusal_keeps_every_field(client):
    choose_role(client, "maya.chen")
    token = csrf_from(client.get("/claims/new"))
    typed = {
        "policy_number": "JVM-PA-18732",
        "incident_date": "2025-01-01",  # before the policy term: refused
        "loss_type": "Hail on the car",
        "summary": "Hail dented the roof and the hood of the car overnight.",
        "location": "Driveway at the insured address",
    }
    response = client.post("/claims", data={**typed, "csrf": token}, follow_redirects=False)
    assert response.status_code == 422
    assert "location" not in response.headers  # the loss summary never goes in a URL
    text = response.text
    assert '<option value="JVM-PA-18732" selected>' in text
    assert 'value="2025-01-01"' in text
    assert 'value="Hail on the car"' in text
    assert 'value="Driveway at the insured address"' in text
    assert f">{typed['summary']}</textarea>" in text
    form = text[text.index('id="first-notice-form"') :]
    assert 'role="alert"' in form[: form.index("</form>")]
    assert "outside the policy term" in form


def test_first_notice_lists_only_policies_in_force(client):
    choose_role(client, "maya.chen")
    text = client.get("/claims/new").text
    options = re.findall(r'<option value="(JVM-[A-Z]{2}-\d+)"', text)
    assert "JVM-HO-17254" not in options  # expired
    assert "JVM-PA-18732" in options and "JVM-HO-20481" in options
    # a link from an expired policy doesn't pre-select it either
    assert 'value="JVM-HO-17254"' not in client.get("/claims/new?policy_number=JVM-HO-17254").text


def test_plain_strips_markdown_marks_but_keeps_the_words():
    text = "## Policy wording\n### Part D\n> Note\n**Six-month premium:** $880\n"
    text += "| Coverage | Limit |\n| --- | --- |\n| Collision deductible | $1,000 |\n"
    out = plain(text)
    for mark in ("#", "**", "|", "---", "> "):
        assert mark not in out
    for words in ("Policy wording", "Part D", "Note", "Six-month premium: $880"):
        assert words in out
    assert "Collision deductible: $1,000" in out
    # a piece cut out of the middle of a row still loses its marks
    assert plain("deductible | $1,000 |") == "deductible: $1,000"


def test_cited_passage_page_reads_as_plain_text_with_readable_dates(client):
    choose_role(client, "eli.brooks")
    text = client.get("/claims/JVM-CL-260015/policy/JVM-DOC-PA-18732-2026?seq=0").text
    document = text[text.index('class="policy-document"') :]
    document = document[: document.index("</pre>")]
    assert "###" not in document and "**" not in document and "| ---" not in document
    assert "in force Apr 15, 2026 to Apr 14, 2027" in text


def test_policy_search_snippets_are_plain_text(client):
    choose_role(client, "eli.brooks")
    token = csrf_from(client.get("/claims/JVM-CL-260015"))
    text = client.post(
        "/claims/JVM-CL-260015/policy-search",
        data={"pq": "another driver hit my car", "csrf": token},
    ).text
    quotes = re.findall(r"<blockquote>(.*?)</blockquote>", text, re.S)
    assert quotes
    assert not any("###" in q or "**" in q for q in quotes)
    assert "(effective Apr 15, 2026)" in text and "loss date Oct 26, 2026" in text


def test_no_internal_words_on_screen(client):
    choose_role(client, "eli.brooks")
    assert "inherited queue" not in client.get("/claims").text
    policy = client.get("/policies/JVM-PA-18732").text
    assert "Polaris mirror" not in policy and "coverage JSON" not in policy
    claim = client.get("/claims/JVM-CL-250902").text
    assert "live mirror" not in claim and "frozen snapshot above" not in claim
    for number in ("JVM-CL-260014", "JVM-CL-260015", "JVM-CL-260016"):
        page = client.get(f"/claims/{number}").text
        assert "Seed created" not in page and "First notice recorded." in page


def test_partner_connection_has_one_name(app):
    with sqlite3.connect(app.state.settings.database_path) as db:
        title = db.execute("SELECT title FROM actors WHERE id = 'fnol.bridge'").fetchone()[0]
    assert title == "Partner connection (system)"


def test_250902_wording_is_tight_and_the_client_sentences_stay(client):
    choose_role(client, "eli.brooks")
    text = client.get("/claims/JVM-CL-250902").text.replace("&#39;", "'")
    request = re.search(r'<textarea id="uw-request"[^>]*>(.*?)</textarea>', text, re.S).group(1)
    assert "dwelling limit and all perils deductible" in request
    assert "They never came over from the old system." in request
    assert text.count("Not migrated") == 2  # once per missing amount in the coverage list
    assert "The dwelling limit never came over from the old system, so it can't be shown." in text
    assert "The deductible never came over from the old system, so it can't be shown." in text


def test_discard_hides_the_empty_draft_and_refusal_hint_reads_as_an_error():
    script = (STATIC / "js" / "app.js").read_text()
    assert "box.hidden = true" in script and "label.hidden = true" in script
    css = (STATIC / "css" / "app.css").read_text()
    assert '.next-step small[role="alert"]' in css
