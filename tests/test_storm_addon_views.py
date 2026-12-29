"""What each assistant may read from the add-on pack (Bea, 29 Dec): two views, kept apart."""

from __future__ import annotations

import json
import sqlite3

import pytest

from app.storm_pipeline.addon import (
    MAX_PAPERS_PER_READ,
    WITH_ADJUSTER,
    FileView,
    NotInThisFile,
    ReviewView,
)


def marked_no(path, claim):
    with sqlite3.connect(path) as conn:
        return [
            r
            for r in conn.execute(
                "SELECT document_id, title FROM cs_storm_papers"
                " WHERE submission_id = ? AND desk_may_read = 'no'",
                (claim,),
            )
        ]


def every_claim(path):
    with sqlite3.connect(path) as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT submission_id FROM cs_storm_people")]


def personal(path, claim):
    with sqlite3.connect(path) as conn:
        holder, address, policy = conn.execute(
            "SELECT p.holder_name, p.property_address, p.policy_number FROM fnol_submissions s"
            " JOIN claims c ON c.id = s.claim_id JOIN policies p ON p.id = c.policy_id"
            " WHERE s.submission_id = ?",
            (claim,),
        ).fetchone()
    return [holder, address.split(",")[0], policy]


def test_the_file_assistant_never_sees_a_paper_marked_no_or_its_title(addon_db):
    hidden = marked_no(addon_db, "RB-7905")
    assert hidden
    view = FileView(addon_db, "RB-7905")
    listed = {p["id"] for p in view.file_papers()}
    for paper_id, _title in hidden:
        assert paper_id not in listed
        assert "error" in view.read_papers([paper_id])[0]
    review = ReviewView(addon_db, "RB-7905")
    assert {p for p, _ in hidden} <= {p["id"] for p in review.file_papers()}


def test_the_file_assistant_has_no_way_to_older_claims_or_repair_records():
    for reach in ("past_claims", "open_past_claim", "repair_records"):
        assert not hasattr(FileView, reach)
    assert hasattr(ReviewView, "past_claims")


def test_a_hold_reads_only_with_the_adjuster(addon_db):
    history = FileView(addon_db, "RB-7922").asked_so_far()
    holds = [h for h in history if h["what"] == "on hold"]
    assert holds and all(h["text"] == WITH_ADJUSTER for h in holds)
    assert "Fence" not in json.dumps(history) and "2025" not in json.dumps(history)


def test_a_decision_reason_stays_with_the_adjuster(addon_db):
    history = FileView(addon_db, "RB-7924").asked_so_far()
    assert [h["text"] for h in history if h["what"] == "decided"] == ["Decided by the adjuster."]


def test_requests_so_far_count_asks_of_the_policyholder(addon_db):
    assert FileView(addon_db, "RB-7920").asks_of_policyholder() == 3


def test_at_most_five_papers_are_read_at_once(addon_db):
    view = FileView(addon_db, "RB-7905")
    ids = [p["id"] for p in view.file_papers()] * 3
    assert len(view.read_papers(ids)) <= MAX_PAPERS_PER_READ


def test_older_claims_show_no_status_reason_or_amount(addon_db):
    past = ReviewView(addon_db, "RB-7909").past_claims()
    assert "JVM-CL-258001" in {c["claim"] for c in past}
    assert all(set(c) == {"claim", "date", "cause", "part"} for c in past)


def test_an_older_claim_opens_only_with_a_reason_and_only_on_this_policy(addon_db):
    view = ReviewView(addon_db, "RB-7909")
    with pytest.raises(ValueError):
        view.open_past_claim("JVM-CL-258001", "  ")
    with pytest.raises(NotInThisFile):
        view.open_past_claim("JVM-CL-248003", "a claim on someone else's home")
    opened = view.open_past_claim("JVM-CL-258001", "Same west slope; the estimate may match.")
    assert opened["reason"].startswith("Same west slope")
    assert any(p.get("text") for p in opened["papers"])


def test_repair_records_are_the_homes_own(addon_db):
    records = ReviewView(addon_db, "RB-7904").repair_records()
    assert records and all(set(r) == {"work", "done_on", "kind", "by"} for r in records)


def test_every_tool_on_every_addon_claim_is_free_of_personal_details(addon_db):
    for claim in every_claim(addon_db):
        file_view, review = FileView(addon_db, claim), ReviewView(addon_db, claim)
        ids = [p["id"] for p in review.file_papers()]
        said = [
            file_view.file_papers(),
            file_view.people_on_claim(),
            file_view.asked_so_far(),
            review.file_papers(),
            review.past_claims(),
            review.repair_records(),
        ]
        for start in range(0, len(ids), MAX_PAPERS_PER_READ):
            chunk = ids[start : start + MAX_PAPERS_PER_READ]
            said += [file_view.read_papers(chunk), review.read_papers(chunk)]
        said += [review.open_past_claim(c["claim"], "check") for c in review.past_claims()]
        text = json.dumps(said).lower()
        for value in personal(addon_db, claim):
            assert value.lower() not in text, claim
        assert "as400" not in text
        for party in file_view.redactor.parties:
            if party.name:
                assert party.name.lower() not in text, claim
        file_text = json.dumps(said[:3]).lower()
        for paper_id, _title in marked_no(addon_db, claim):
            assert paper_id.lower() not in file_text, claim


def test_an_unknown_report_is_refused(addon_db):
    with pytest.raises(NotInThisFile):
        FileView(addon_db, "RB-0000")
