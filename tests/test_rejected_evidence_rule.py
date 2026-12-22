"""Rejected evidence: the panel follows the desk's own rule (2 verified records)."""

from __future__ import annotations

from app.modernization.missing_item import find_missing


def claim():
    return {
        "claim_number": "JVM-CL-260099",
        "status": "EVIDENCE_REQUIRED",
        "coverage_snapshot_json": '{"schemaVersion": 2, "limits": {}, "deductibles": {}}',
    }


def test_rejected_record_does_not_block_when_two_are_verified():
    # app/services/claims.py allows decision review at verified_count >= 2; rejected doesn't count.
    evidence = [{"status": "VERIFIED"}, {"status": "VERIFIED"}, {"status": "REJECTED"}]
    codes = [item.code for item in find_missing(claim(), evidence).items]
    assert "needs_verified_evidence" not in codes


def test_rejected_records_alone_are_not_usable():
    codes = [item.code for item in find_missing(claim(), [{"status": "REJECTED"}]).items]
    assert "no_evidence" in codes and "needs_verified_evidence" in codes
