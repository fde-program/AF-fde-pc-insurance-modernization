"""Record that an adjuster turned down a suggested next-step note (ticket T22).

Dana's auditors want to see that a suggestion was made and that a person chose not to use it.
One audit entry is written: who (from the sign-in), when, the claim and the codes of the
missing items the draft named. The draft text is never stored, and the claim, its evidence and
its status are never changed. The missing items are worked out here on the server, from the
claim as it is now, never taken from the browser.
"""

from __future__ import annotations

from app.db import transaction
from app.domain import Role
from app.modernization.missing_item import find_missing
from app.modernization.next_request import REFUSED, _allowed
from app.repositories import Repositories
from app.services.common import record_audit, utc_now

ACTION = "next_step.draft_discarded"


class Refused(Exception):
    """Not allowed, or no such claim: the same words either way, so nothing is revealed."""

    def __init__(self) -> None:
        super().__init__(REFUSED)


def record_draft_discarded(repos: Repositories, actor_id: str, claim_number: str) -> dict:
    # Only adjusters see the Next step panel, so only an adjuster can turn a draft down.
    actor = repos.get_actor(actor_id)
    if not _allowed(repos, actor_id) or actor is None or actor.role is not Role.ADJUSTER:
        raise Refused()
    claim = repos.get_claim(claim_number)
    if claim is None:
        raise Refused()
    check = find_missing(
        {
            "claim_number": claim["claim_number"],
            "status": claim["status"],
            "coverage_snapshot_json": claim["coverage_snapshot"],
        },
        claim["evidence"],
    )
    details = {"missing_items": [item.code for item in check.items]}
    with transaction(repos.database_path) as connection:
        record_audit(
            connection,
            actor_id=actor_id,
            action=ACTION,
            entity_type="claim",
            entity_id=claim["claim_number"],
            details=details,
            created_at=utc_now(),
        )
    return details
