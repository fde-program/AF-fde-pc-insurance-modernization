"""More Week 4 boxes, 30 Dec: checks the tickets name that had no code or test yet."""

from __future__ import annotations

import json
import shutil

import pytest

from app.modernization.evidence_prompt import DECISION_WORDS
from tests.storm_support import SET, FakeModel, findings, make_deps, queue_report, run

# ---- T31: the same invoice number and firm on another claim -----------------------------------


@pytest.fixture(scope="module")
def shared_number_set(tmp_path_factory):
    """The claims set with RB-7838's estimate E-630 (Quillan Restoration) also on RB-7821, and,
    as the control, a Quillan estimate with another number on RB-7803."""
    root = tmp_path_factory.mktemp("shared_number")
    target = root / "claims_set"
    shutil.copytree(SET, target, ignore=shutil.ignore_patterns("photos", "policy_documents"))
    (target / "photos").symlink_to(SET / "photos")
    (target / "policy_documents").symlink_to(SET / "policy_documents")
    docs_file = target / "storm" / "documents.jsonl"
    rows = [json.loads(line) for line in docs_file.read_text().splitlines() if line.strip()]
    e630 = next(r for r in rows if r["document_id"] == "JVM-EV-262121")
    again = {**e630, "document_id": "JVM-EV-299630", "submission_id": "RB-7821"}
    other_number = {
        **e630,
        "document_id": "JVM-EV-299631",
        "submission_id": "RB-7803",
        "fields": {**e630["fields"], "number": "E-631"},
    }
    docs_file.write_text("".join(json.dumps(r) + "\n" for r in [*rows, again, other_number]))
    return target


def test_the_same_number_and_firm_on_another_claim_flags_both_with_the_sources(
    tmp_path, masked12, shared_number_set
):
    deps = make_deps(tmp_path, masked12, fixtures=shared_number_set, model=FakeModel(masked12[0]))
    for claim in ("RB-7838", "RB-7821", "RB-7803"):
        queue_report(deps, claim, "2027-01-31")
    _, states = run(deps)
    assert all("paper_checks" in s["steps_ran"] for s in states.values())

    on_7821 = findings(deps, "RB-7821")["same-number-other-claim:JVM-EV-299630"]
    assert on_7821["kind"] == "fraud_flag"
    assert "E-630" in on_7821["text"] and "RB-7838 (JVM-EV-262121)" in on_7821["text"]
    on_7838 = findings(deps, "RB-7838")["same-number-other-claim:JVM-EV-262121"]
    assert "RB-7821 (JVM-EV-299630)" in on_7838["text"]
    for f in (on_7821, on_7838):
        assert not DECISION_WORDS.search(f["text"]) and "fraud" not in f["text"].lower()

    # the control: the same firm with a different number is ordinary
    assert not [k for k in findings(deps, "RB-7803") if k.startswith("same-number-other-claim")]


def test_without_a_shared_number_nothing_flags_on_the_real_set(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    for claim in ("RB-7838", "RB-7821", "RB-7815"):
        queue_report(deps, claim, "2027-01-31")
    run(deps)
    for claim in ("RB-7838", "RB-7821", "RB-7815"):
        assert not [k for k in findings(deps, claim) if k.startswith("same-number-other-claim")]
