"""Week 1 boxes carried forward: T6 loss location and seed-data scrub, T2 unknown placeholder,
T4 "Awaiting backfill" in search results, T3 coverage link on coverage questions."""

from __future__ import annotations

import json

import pytest

from app.modernization.evidence_prompt import build_messages, privacy_problems
from app.repositories import Repositories
from app.seed import CLAIMS, POLICIES, seed_database
from tests.conftest import choose_role


@pytest.fixture
def repos(tmp_path):
    path = tmp_path / "carry.db"
    seed_database(path)
    return Repositories(path)


def _seed_claim_for(policy_number: str) -> str:
    return next(c["claim_number"] for c in CLAIMS if c["policy"] == policy_number)


def test_seed_name_address_and_loss_location_in_a_note_never_reach_the_model(repos):
    policy_number, holder_name, property_address = POLICIES[0][:3]
    claim = repos.get_claim(_seed_claim_for(policy_number))
    assert claim["holder_name"] == holder_name
    location = claim["location"]
    note = f"Statement: {holder_name} called from {property_address}. Damage is at the {location}."
    claim["evidence"] = [
        *claim["evidence"],
        {
            "evidence_number": "JVM-EV-999999",
            "status": "RECEIVED",
            "category": "statement",
            "body": note,
        },
    ]
    built = build_messages(claim)
    text = json.dumps(built["messages"]) + built["system"]
    for secret in (holder_name, property_address, location, *holder_name.split()):
        assert secret.lower() not in text.lower(), secret
    assert privacy_problems(built, claim) == []


def test_unknown_placeholder_is_never_matched_as_a_reference(client):
    placeholder = "AS400-000000"
    claim_number = next(c["claim_number"] for c in CLAIMS if c["legacy_case_ref"] == placeholder)
    choose_role(client, "eli.brooks")
    # Searching the claims list by the placeholder finds nothing: it is not a lookup key.
    for query in (placeholder, "000000"):
        assert claim_number not in client.get("/claims", params={"q": query}).text
    # The claim page shows it as unknown, never as a plain reference.
    page = client.get(f"/claims/{claim_number}").text
    assert "Unknown (pre-migration)" in page
    # No other claim shares the placeholder as if it linked them.
    assert sum(c["legacy_case_ref"] == placeholder for c in CLAIMS) == 1


def test_note_search_results_show_awaiting_backfill(client):
    choose_role(client, "eli.brooks")
    text = client.get("/claims/JVM-CL-250871", params={"q": "skylight"}).text
    hits = text.split("Notes that match", 1)[1].split("</ul>", 1)[0]
    assert "Awaiting backfill" in hits


def test_coverage_question_links_to_the_coverage_section(client):
    choose_role(client, "eli.brooks")
    text = client.get("/claims/JVM-CL-250871", params={"q": "what is the deductible"}).text
    assert 'href="#coverage"' in text and 'id="coverage"' in text
    plain = client.get("/claims/JVM-CL-250871", params={"q": "skylight"}).text
    assert "see the claim's coverage section" not in plain
