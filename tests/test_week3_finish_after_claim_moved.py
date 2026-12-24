"""Codex P1 (24 Dec): finishing an interrupted approval never applies it to a claim that moved on.

The adjuster approved the claim as it was. If someone changed its status before "Finish", the old
approval is not applied; the person is told to ask the agent again. Scripted model, no network.
"""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from app.domain import ClaimStatus
from app.modernization.claim_review import ReviewError
from app.repositories import Repositories
from app.services.claims import ClaimService
from tests.test_week3_claim_review import CLAIM, ask, desk, paths, propose, status  # noqa: F401


def _interrupted_approval(paths, monkeypatch):  # noqa: F811
    d = desk(paths, propose(), AIMessage(content="Moved to review."))
    ask(d)
    (draft,) = d.drafts()
    real_invoke = d.agent.invoke

    def crash(*args, **kwargs):
        raise RuntimeError("process stopped")

    monkeypatch.setattr(d.agent, "invoke", crash)
    with pytest.raises(RuntimeError):
        d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    monkeypatch.setattr(d.agent, "invoke", real_invoke)
    return d, draft


def test_finish_refuses_when_the_claim_moved_after_the_approval(paths, monkeypatch):  # noqa: F811
    d, draft = _interrupted_approval(paths, monkeypatch)
    # Meanwhile an adjuster moves the claim by hand: into review, then back to waiting on evidence.
    repos = Repositories(paths[0])
    eli = repos.get_actor("eli.brooks")
    service = ClaimService(repos)
    service.transition(
        actor=eli, claim_number=CLAIM, target=ClaimStatus.UNDER_REVIEW, note="By hand."
    )
    service.transition(
        actor=eli, claim_number=CLAIM, target=ClaimStatus.EVIDENCE_REQUIRED, note="Photos missing."
    )
    # EVIDENCE_REQUIRED -> UNDER_REVIEW is allowed, so without the check the old approval would
    # quietly move the claim back into review.
    with pytest.raises(ReviewError, match="changed after the approval was saved"):
        d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert status(paths) == "EVIDENCE_REQUIRED"


def test_finish_still_works_when_nothing_changed(paths, monkeypatch):  # noqa: F811
    d, draft = _interrupted_approval(paths, monkeypatch)
    d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert status(paths) == "UNDER_REVIEW"


def test_a_status_change_in_the_same_second_before_the_approval_does_not_block_finish(
    paths,  # noqa: F811
    monkeypatch,
):
    """Codex P2: times are to the second, so the boundary is the history row id, not the time."""
    from app.db import connect
    from app.modernization import claim_review

    monkeypatch.setattr(claim_review, "utc_now", lambda: "2026-12-24T10:00:00Z")
    with connect(paths[0]) as connection:  # a history row from just before, in the same second
        connection.execute(
            "INSERT INTO claim_events(claim_id, event_type, from_status, to_status, note,"
            " actor_id, created_at) SELECT id, 'STATUS_CHANGED', 'SUBMITTED', 'SUBMITTED',"
            " 'Earlier the same second.', 'eli.brooks', '2026-12-24T10:00:00Z'"
            " FROM claims WHERE claim_number = ?",
            (CLAIM,),
        )
        connection.commit()
    d, draft = _interrupted_approval(paths, monkeypatch)
    d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert status(paths) == "UNDER_REVIEW"
