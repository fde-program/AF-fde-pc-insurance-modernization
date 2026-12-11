"""Week 1 Codex review fixes (code-review.md findings 21 and up)."""

from __future__ import annotations

import pytest

from app.modernization.evidence_prompt import _digits, check_output


def _claim(note: str) -> dict:
    return {
        "claim_number": "JVM-CL-999001",
        "holder_name": "",
        "property_address": "",
        "summary": "",
        "legacy_case_ref": "",
        "coverage_snapshot": None,
        "evidence": [
            {"evidence_number": "JVM-EV-999001", "status": "VERIFIED", "body": note, "title": ""}
        ],
    }


def _answer(open_item: str) -> dict:
    return {
        "claim_number": "JVM-CL-999001",
        "evidence_count": 1,
        "verified_count": 1,
        "facts": [{"text": "Roof repair estimate received.", "evidence_number": "JVM-EV-999001"}],
        "open_items": [open_item],
        "coverage_note": None,
        "not_found": [],
    }


@pytest.mark.parametrize(
    ("a", "b"), [("1,200", "1200.00"), ("100", "100.0"), ("100.99", "100.990")]
)
def test_same_amount_normalises_the_same(a, b):
    assert _digits(a) == _digits(b)


@pytest.mark.parametrize(("a", "b"), [("100.99", "100.01"), ("100", "100.99")])
def test_changed_cents_are_a_different_amount(a, b):
    assert _digits(a) != _digits(b)


def test_gate_rejects_an_amount_with_changed_cents():
    claim = _claim("Roof repair estimate received for $100.99.")
    problems = check_output(_answer("Estimate of $100.01 needs a second quote."), claim)
    assert any("amount $100.01" in p for p in problems)


def test_gate_accepts_the_same_amount_written_differently():
    claim = _claim("Roof repair estimate received for $1,200.00.")
    problems = check_output(_answer("Estimate of $1200 needs a second quote."), claim)
    assert not [p for p in problems if "amount" in p]
