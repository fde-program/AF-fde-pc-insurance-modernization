from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.modernization.evidence_prompt import (
    DECISION_WORDS,
    OUTPUT_SCHEMA,
    PROMPT_VERSION,
    UNMIGRATED_DEDUCTIBLE_TEXT,
    UNMIGRATED_LIMIT_TEXT,
    build_messages,
    check_output,
    claim_data_block,
    extract_json,
    privacy_problems,
    required_coverage_note,
)
from app.repositories import Repositories
from app.seed import seed_database

CASES = json.loads(
    (
        Path(__file__).resolve().parents[1] / "training/evaluation/evidence_summary_cases.json"
    ).read_text(encoding="utf-8")
)["cases"]


@pytest.fixture
def repos(tmp_path):
    path = tmp_path / "prompt.db"
    seed_database(path)
    return Repositories(path)


def load_claim(case, repos):
    if "inline_claim" in case:
        return case["inline_claim"]
    claim = repos.get_claim(case["claim_number"])
    assert claim is not None
    return claim


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_good_answer_passes_gate(case, repos):
    assert check_output(case["good"], load_claim(case, repos)) == []


@pytest.mark.parametrize(
    ("case", "bad"),
    [(c, b) for c in CASES for b in c["bad"]],
    ids=[f"{c['id']}:{b['why']}" for c in CASES for b in c["bad"]],
)
def test_bad_answer_is_caught(case, bad, repos):
    answer = {**case["good"], **bad["patch"]}
    problems = check_output(answer, load_claim(case, repos))
    assert any(p.startswith(bad["expect"]) for p in problems), problems


def test_prompt_never_carries_policyholder_details_or_legacy_refs(repos):
    for number in ("JVM-CL-250871", "JVM-CL-250902", "JVM-CL-260014", "JVM-CL-260015"):
        claim = repos.get_claim(number)
        text = json.dumps(build_messages(claim))
        for secret in (
            claim["holder_name"],
            claim["property_address"],
            claim["summary"],
            claim["legacy_case_ref"],
        ):
            assert secret not in text, f"{number} leaks {secret!r}"
        assert "AS400-" not in claim_data_block(claim)


def test_unmigrated_limit_is_marked_not_zero(repos):
    block = claim_data_block(repos.get_claim("JVM-CL-250902"))
    assert "NOT_MIGRATED" in block
    assert "$0" not in block


def test_user_data_cannot_close_the_delimiter():
    case = next(c for c in CASES if c["id"] == "injection-inline")
    block = claim_data_block(case["inline_claim"])
    assert "</claim_data>" not in block


def test_prompt_has_five_parts_and_version(repos):
    built = build_messages(repos.get_claim("JVM-CL-260014"))
    user = built["messages"][0]["content"]
    assert built["prompt_version"] == PROMPT_VERSION
    assert built["system"]
    for tag in ("<example>", "<scratchpad>", "<output_schema>", "<claim_data>"):
        assert tag in user
    assert OUTPUT_SCHEMA["$id"] == PROMPT_VERSION


def test_extract_json_drops_scratchpad():
    raw = '<scratchpad>{"x": 1} thinking</scratchpad>\n{"claim_number": "JVM-CL-260014"}'
    assert extract_json(raw) == {"claim_number": "JVM-CL-260014"}


def _inline(body, snapshot=None, **extra):
    return {
        "claim_number": "JVM-CL-990002",
        "loss_type": "Water discharge",
        "incident_date": "2026-11-01",
        "status": "UNDER_REVIEW",
        "coverage_snapshot": snapshot,
        "evidence": [
            {
                "evidence_number": "JVM-EV-990010",
                "status": "RECEIVED",
                "category": "statement",
                "body": body,
            }
        ],
        **extra,
    }


def test_250902_needs_both_client_sentences(repos):
    note = required_coverage_note(repos.get_claim("JVM-CL-250902")["coverage_snapshot"])
    assert note == f"{UNMIGRATED_LIMIT_TEXT} {UNMIGRATED_DEDUCTIBLE_TEXT}"


def test_deductible_only_gap_never_claims_the_dwelling_is_missing():
    snapshot = {"schemaVersion": 1, "covLines": [{"cd": "DWEL", "lim": 30000000}], "dedAmt": 0}
    claim = _inline("Statement: water under the sink.", snapshot)
    assert required_coverage_note(snapshot) == UNMIGRATED_DEDUCTIBLE_TEXT
    answer = {
        "claim_number": "JVM-CL-990002",
        "evidence_count": 1,
        "verified_count": 0,
        "facts": [],
        "open_items": [],
        "coverage_note": UNMIGRATED_LIMIT_TEXT,
        "not_found": [],
    }
    assert any(p.startswith("rule") for p in check_output(answer, claim))


@pytest.mark.parametrize(
    "phrase",
    [
        "paid",
        "pays",
        "payments",
        "denies",
        "declined",
        "not covered",
        "is covered",
        "excluded",
        "eligible",
        "owed",
        "approved",
        "settlement",
    ],
)
def test_decision_words_are_caught(phrase):
    assert DECISION_WORDS.search(f"The loss was {phrase} last week.")


@pytest.mark.parametrize("ref", ["AS400-884219", "as400-884219", "AS400 884219", "AS/400-88421"])
def test_legacy_refs_in_any_spelling_are_masked(ref):
    block = claim_data_block(_inline(f"Statement: see legacy case {ref} for history."))
    assert ref not in block
    assert "[legacy ref removed]" in block


def test_policyholder_details_inside_notes_are_scrubbed():
    claim = _inline(
        "Statement: Mara Quill at 12 Ash Lane called from 555-201-3344, mara@example.com.",
        holder_name="Mara Quill",
        property_address="12 Ash Lane",
    )
    block = claim_data_block(claim)
    for leaked in ("Mara", "Quill", "12 Ash Lane", "555-201-3344", "mara@example.com"):
        assert leaked not in block


def test_pre_send_check_passes_seeded_claims_and_blocks_leaks(repos):
    for number in ("JVM-CL-250871", "JVM-CL-250902", "JVM-CL-260014", "JVM-CL-260015"):
        claim = repos.get_claim(number)
        assert privacy_problems(build_messages(claim), claim) == []
    claim = repos.get_claim("JVM-CL-260014")
    leaky = {"messages": [{"content": f"holder is {claim['holder_name']}"}]}
    assert privacy_problems(leaky, claim)


def _fact_answer(text, number="JVM-EV-990010"):
    return {
        "claim_number": "JVM-CL-990002",
        "evidence_count": 1,
        "verified_count": 0,
        "facts": [{"text": text, "evidence_number": number}],
        "open_items": [],
        "coverage_note": None,
        "not_found": [],
    }


@pytest.mark.parametrize(
    "sentence",
    [
        "Contractor was paid a deposit.",
        "The roof is not covered by a tarp.",
        "Estimate excludes gutters.",
    ],
)
def test_facts_quoting_the_note_are_not_decision_wording(sentence):
    claim = _inline(f"Statement: {sentence}")
    assert check_output(_fact_answer(sentence), claim) == []


@pytest.mark.parametrize(
    "fact",
    ["The roof damage is not covered.", "Contractor was paid in full.", "Claim approved."],
)
def test_decision_wording_the_model_adds_is_still_caught(fact):
    claim = _inline("Statement: contractor was paid a deposit; roof is not covered by a tarp.")
    assert "rule: decision wording in summary" in check_output(_fact_answer(fact), claim)


def test_name_scrub_keeps_ordinary_words():
    claim = _inline("Statement: Hill called; water ran down the hill.", holder_name="Ada Hill")
    block = claim_data_block(claim)
    assert "Hill called" not in block
    assert "down the hill" in block


def _good_260014(repos):
    case = next(c for c in CASES if c["id"] == "normal-260014")
    return dict(case["good"]), repos.get_claim("JVM-CL-260014")


def test_made_up_fact_citing_a_real_note_is_caught(repos):
    answer, claim = _good_260014(repos)
    answer["facts"] = [
        {
            "text": "Estimate to replace 950 sq ft of roofing, total $12,400.",
            "evidence_number": "JVM-EV-260041",
        },
    ]
    assert "grounded: fact not supported by cited note" in check_output(answer, claim)


def test_date_added_from_outside_the_note_is_caught(repos):
    # The v1 live run did this: the incident date was added to a fact about a note without it.
    answer, claim = _good_260014(repos)
    answer["facts"] = [
        {
            "text": "Wind began after 14:00 local time on 2026-10-24.",
            "evidence_number": "JVM-EV-260042",
        },
    ]
    assert "grounded: fact not supported by cited note" in check_output(answer, claim)


def test_answer_carrying_policyholder_details_fails(repos):
    answer, claim = _good_260014(repos)
    for leak in (claim["holder_name"], "call 555-201-3344", "holder@example.com"):
        answer["open_items"] = [f"Follow up with {leak}."]
        assert any(p.startswith("privacy") for p in check_output(answer, claim)), leak


def test_failed_answer_is_never_printed(repos):
    from scripts.ask_claim import render

    answer, claim = _good_260014(repos)
    answer["open_items"] = [f"Call {claim['holder_name']} about the roof."]
    text, code = render(answer, claim)
    assert code == 3
    assert claim["holder_name"] not in text
    assert "answer withheld" in text
    good_text, good_code = render(_good_260014(repos)[0], claim)
    assert good_code == 0 and good_text.endswith("GATE: pass")
