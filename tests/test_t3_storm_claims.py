"""T3: five made-up open storm claims and the reading-time check kit."""

from __future__ import annotations

import sqlite3

from app.config import FIXTURES_DIR
from app.domain import ClaimStatus
from app.modernization.evidence_prompt import EMAIL, PHONE
from app.modernization.storm_claims import STORM_CLAIMS_FILE, add_storm_claims, load_storm_claims
from app.seed import CLAIMS, EVIDENCE, seed_database
from scripts import load_storm_claims as loader
from scripts import score_reading_time
from tests.conftest import choose_role

OPEN = {
    ClaimStatus.SUBMITTED,
    ClaimStatus.UNDER_REVIEW,
    ClaimStatus.EVIDENCE_REQUIRED,
    ClaimStatus.READY_DECISION,
}


def _counts(path) -> dict[str, int]:
    with sqlite3.connect(path) as connection:
        return {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608
            for table in ("policies", "claims", "evidence", "claim_events", "audit_log")
        }


def test_five_open_storm_claims_with_eight_to_twelve_notes_each():
    data = load_storm_claims()
    assert data["fictional"] is True
    claims = data["claims"]
    assert len(claims) == 5
    for claim in claims:
        assert ClaimStatus(claim["status"]) in OPEN
        assert 8 <= len(claim["evidence"]) <= 12
        assert claim["designed_need"] and claim["designed_urgency"]
    numbers = [e["evidence_number"] for c in claims for e in c["evidence"]]
    assert len(numbers) == len(set(numbers))


def test_storm_claims_hold_no_phone_numbers_or_email_addresses():
    text = STORM_CLAIMS_FILE.read_text()
    assert not PHONE.search(text)
    assert not EMAIL.search(text)


def test_storm_claims_are_not_start_up_data():
    storm = {c["claim_number"] for c in load_storm_claims()["claims"]}
    assert storm.isdisjoint(c["claim_number"] for c in CLAIMS)
    storm_notes = {
        e["evidence_number"] for c in load_storm_claims()["claims"] for e in c["evidence"]
    }
    assert storm_notes.isdisjoint(e["evidence_number"] for e in EVIDENCE)


def test_adding_storm_claims_only_adds_and_twice_is_harmless(tmp_path):
    path = tmp_path / "storm.db"
    seed_database(path)
    before = _counts(path)
    with sqlite3.connect(path) as connection:
        seeded = connection.execute("SELECT * FROM claims ORDER BY id").fetchall()
    added = add_storm_claims(path)
    assert len(added) == 5
    after = _counts(path)
    assert after["claims"] == before["claims"] + 5
    assert after["policies"] == before["policies"] + 5
    assert after["evidence"] == before["evidence"] + 50
    assert after["audit_log"] == before["audit_log"]
    with sqlite3.connect(path) as connection:
        kept = connection.execute(
            "SELECT * FROM claims ORDER BY id LIMIT ?", (len(seeded),)
        ).fetchall()
    assert kept == seeded
    assert add_storm_claims(path) == []
    assert _counts(path) == after
    seed_database(path)  # same start-up data version: the storm claims stay
    assert _counts(path) == after


def test_the_desk_shows_a_storm_claim_and_searches_its_notes(app, client):
    add_storm_claims(app.state.settings.database_path)
    choose_role(client, "eli.brooks")
    page = client.get("/claims/JVM-CL-261003", params={"q": "Were any windows smashed?"})
    assert page.status_code == 200
    hits = page.text.split("Notes that match", 1)[1].split("</ul>", 1)[0]
    assert hits.index("JVM-EV-261022") < hits.index("JVM-EV-261024")  # the answer comes first
    assert "JVM-EV-261027" not in hits


def test_loader_refuses_the_desks_own_database(monkeypatch, tmp_path):
    desk = tmp_path / "desk.db"
    monkeypatch.setenv("LOSS_DESK_DB", str(desk))
    assert loader.main(["--db", str(desk)]) == 2
    assert not desk.exists()
    other = tmp_path / "storm-check.db"
    assert loader.main(["--db", str(other)]) == 0
    assert _counts(other)["claims"] == len(CLAIMS) + 5


def test_blank_reading_time_sheet_says_it_is_not_filled_in():
    sheet = FIXTURES_DIR / "storm_claims" / "reading_time_sheet.csv"
    result = score_reading_time.score(sheet)
    assert result.rows == 5 and result.complete == 0
    assert "isn't filled in yet" in score_reading_time.report(result)


def test_filled_sheet_is_scored_against_the_proposed_targets(tmp_path):
    sheet = tmp_path / "filled.csv"
    header = (FIXTURES_DIR / "storm_claims" / "reading_time_sheet.csv").read_text().splitlines()[0]
    rows = [
        "JVM-CL-261001,09:00,09:02,tarp,High,09:30,09:36,tarp,High,yes,",
        "JVM-CL-261002,09:02,09:04,limit,Low,09:36,09:40,limit,Low,yes,",
        "JVM-CL-261003,09:04,09:05,routine,Low,09:40,09:43,routine,Low,yes,",
        "JVM-CL-261004,09:05,09:07,endorsement,Medium,09:43,09:49,endorsement,High,no,urgency",
        "JVM-CL-261005,09:07,09:09,inspect,Medium,09:49,09:55,inspect,Medium,yes,",
    ]
    sheet.write_text("\n".join([header, *rows]) + "\n")
    result = score_reading_time.score(sheet)
    assert (result.complete, result.same_call) == (5, 4)
    assert (result.summary_minutes, result.full_minutes) == (9.0, 25.0)
    assert result.misses == ("JVM-CL-261004",)
    text = score_reading_time.report(result)
    assert "Both targets met." in text and "not proof" in text


def test_loader_never_writes_to_the_default_desk_file(monkeypatch):
    monkeypatch.delenv("LOSS_DESK_DB", raising=False)
    desk = loader.Settings().database_path
    existed = desk.exists()
    assert loader.main(["--db", str(desk)]) == 2
    assert desk.exists() == existed
