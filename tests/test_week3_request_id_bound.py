"""Codex P1: a request id counts as a replay only for the same claim and target."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.domain import ClaimStatus, DomainError
from app.repositories import Repositories
from app.seed import seed_database
from app.services.claims import ClaimService


@pytest.fixture
def service(tmp_path: Path):
    db = tmp_path / "desk.db"
    seed_database(db)
    repos = Repositories(db)
    return ClaimService(repos), repos.get_actor("eli.brooks")


def test_same_change_replays_once(service):
    svc, eli = service
    args = dict(actor=eli, claim_number="JVM-CL-260016", target=ClaimStatus.UNDER_REVIEW)
    first = svc.transition(**args, note="Intake is complete.", idempotency_key="req-9")
    assert svc.transition(**args, note="Intake is complete.", idempotency_key="req-9") == first


def test_reused_id_for_another_change_is_refused(service):
    svc, eli = service
    svc.transition(
        actor=eli,
        claim_number="JVM-CL-260016",
        target=ClaimStatus.UNDER_REVIEW,
        note="Intake is complete.",
        idempotency_key="req-9",
    )
    with pytest.raises(DomainError, match="different change"):
        svc.transition(
            actor=eli,
            claim_number="JVM-CL-260015",
            target=ClaimStatus.UNDER_REVIEW,
            note="Evidence is complete.",
            idempotency_key="req-9",
        )
