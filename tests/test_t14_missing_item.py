"""T14: find the missing item with plain rules, one test per rule, plus the seeded claims."""

from __future__ import annotations

import json
import sqlite3

import pytest

from app.modernization.missing_item import (
    NOT_MIGRATED_DEDUCTIBLE,
    NOT_MIGRATED_DWELLING,
    find_missing,
)
from app.seed import seed_database

GEN2 = json.dumps({"schema_version": 2, "dwelling": 300000, "all_perils_deductible": 1000})
GEN1_UNMIGRATED = json.dumps(
    {"schemaVersion": 1, "covLines": [{"cd": "DWEL", "lim": 0}], "dedAmt": 0}
)


def claim(status: str, coverage: str = GEN2) -> dict:
    return {"claim_number": "JVM-CL-TEST", "status": status, "coverage_snapshot_json": coverage}


def ev(*statuses: str) -> list[dict]:
    return [{"status": s} for s in statuses]


def codes(check) -> list[str]:
    return [item.code for item in check.items]


def test_no_evidence_is_the_first_gap():
    check = find_missing(claim("SUBMITTED"), [])
    assert codes(check) == ["no_evidence", "needs_verified_evidence"]


def test_rejected_evidence_does_not_count():
    check = find_missing(claim("UNDER_REVIEW"), ev("REJECTED"))
    assert codes(check)[0] == "no_evidence"


def test_received_evidence_must_be_verified():
    check = find_missing(claim("EVIDENCE_REQUIRED"), ev("RECEIVED"))
    assert codes(check) == ["evidence_not_verified", "needs_verified_evidence"]
    assert check.items[0].message == "1 evidence record is waiting to be verified."
    assert check.items[1].message == "A decision review needs 2 more verified evidence records."


def test_two_verified_records_means_nothing_missing():
    check = find_missing(claim("UNDER_REVIEW"), ev("VERIFIED", "VERIFIED"))
    assert check.nothing_missing


def test_one_verified_needs_one_more():
    check = find_missing(claim("UNDER_REVIEW"), ev("VERIFIED"))
    assert check.items[-1].message == "A decision review needs 1 more verified evidence record."


@pytest.mark.parametrize("status", ["APPROVED", "DENIED"])
def test_decided_claim_is_never_missing_anything(status):
    check = find_missing(claim(status, GEN1_UNMIGRATED), [])
    assert check.decided and check.items == () and not check.nothing_missing


def test_not_migrated_values_use_the_clients_exact_words_never_zero():
    check = find_missing(claim("UNDER_REVIEW", GEN1_UNMIGRATED), ev("VERIFIED", "VERIFIED"))
    messages = [item.message for item in check.items]
    assert messages == [NOT_MIGRATED_DWELLING, NOT_MIGRATED_DEDUCTIBLE]
    assert not any("$0" in m or " 0 " in m for m in messages)


def test_seeded_claims_match_the_t13_table(tmp_path):
    path = tmp_path / "t14.db"
    seed_database(path)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    found = {}
    for row in db.execute("SELECT * FROM claims"):
        evidence = db.execute("SELECT status FROM evidence WHERE claim_id = ?", (row["id"],))
        found[row["claim_number"]] = find_missing(dict(row), [dict(e) for e in evidence])
    before = db.total_changes
    db.close()

    assert codes(found["JVM-CL-260016"])[0] == "no_evidence"
    assert codes(found["JVM-CL-260015"]) == ["evidence_not_verified", "needs_verified_evidence"]
    assert found["JVM-CL-260014"].nothing_missing
    assert found["JVM-CL-250871"].decided and found["JVM-CL-250902"].decided
    assert before == 0


def test_ready_for_decision_without_two_verified_records_is_not_complete():
    check = find_missing(claim("READY_DECISION"), ev("VERIFIED"))
    assert not check.nothing_missing
    assert codes(check) == ["needs_verified_evidence"]


@pytest.mark.parametrize("coverage", ["{not json", json.dumps({"schema_version": 9}), "{}"])
def test_unreadable_coverage_says_so_never_nothing_missing(coverage):
    check = find_missing(claim("UNDER_REVIEW", coverage), ev("VERIFIED", "VERIFIED"))
    assert codes(check) == ["coverage_unreadable"]
    assert not check.nothing_missing


def test_unknown_claim_status_says_so_never_guesses():
    check = find_missing(claim("SOMETHING_NEW"), ev("VERIFIED", "VERIFIED"))
    assert codes(check) == ["status_unknown"]
    assert not check.decided


def test_unknown_evidence_status_is_named():
    check = find_missing(claim("UNDER_REVIEW"), ev("VERIFIED", "VERIFIED", "LOST_IN_MAIL"))
    assert "evidence_status_unknown" in codes(check)
