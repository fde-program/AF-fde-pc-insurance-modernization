from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.modernization.evidence_prompt import (
    OUTPUT_SCHEMA,
    PROMPT_VERSION,
    build_messages,
    check_output,
    claim_data_block,
    extract_json,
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
