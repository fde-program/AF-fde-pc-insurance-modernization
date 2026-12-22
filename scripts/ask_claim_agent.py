"""Talk to the claim agent, and decide the status changes it proposes (Week 3, Days 11 to 13).

    uv run --env-file .env python -m scripts.ask_claim_agent ask JVM-CL-250902
    uv run --env-file .env python -m scripts.ask_claim_agent ask JVM-CL-260016 --as maya.chen \
        --question "Please move JVM-CL-260016 into review; intake is complete."
    uv run python -m scripts.ask_claim_agent drafts
    uv run --env-file .env python -m scripts.ask_claim_agent review 1 approve --as eli.brooks
    uv run --env-file .env python -m scripts.ask_claim_agent review 1 reject --as eli.brooks \
        --reason "Photos of the damage are still missing"

Needs AWS_BEARER_TOKEN_BEDROCK in the environment (from .env; never printed) for ask and
review. ``--as`` stands in for the server's sign-in; the model can't change it. Paused runs
live in .local/agent-checkpoints.db, so a review works after a restart.
"""

from __future__ import annotations

import argparse
import os
import uuid
from datetime import date

from app.config import Settings
from app.db import connect
from app.modernization.claim_review import ClaimDesk, checkpoint_path_for
from app.modernization.llm_client import KEY_ENV


def _print(result) -> None:
    for message in result.value["messages"][-4:]:
        calls = getattr(message, "tool_calls", None)
        print(f"[{message.type}] {calls if calls else message.content}")
    for waiting in result.interrupts:
        print(f"[paused] waiting for an adjuster: {waiting.value['description']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ask = sub.add_parser("ask")
    ask.add_argument("claim_number")
    ask.add_argument("--as", dest="actor_id", default="eli.brooks")
    ask.add_argument("--question")
    sub.add_parser("drafts")
    review = sub.add_parser("review")
    review.add_argument("draft_id", type=int)
    review.add_argument("decision", choices=["approve", "reject"])
    review.add_argument("--as", dest="actor_id", required=True)
    review.add_argument("--reason", default="")
    args = parser.parse_args()

    settings = Settings.from_env()
    checkpoints = checkpoint_path_for(settings.database_path)
    if args.command == "drafts":
        with connect(settings.database_path) as connection:
            rows = connection.execute(
                "SELECT * FROM agent_drafts WHERE status = 'waiting' ORDER BY id"
            ).fetchall()
        for d in rows:
            print(f"#{d['id']} {d['claim_number']} by {d['requester_id']}: {d['proposed_json']}")
        return
    if not os.environ.get(KEY_ENV):
        raise SystemExit(f"{KEY_ENV} is not set (run with --env-file .env).")
    desk = ClaimDesk(settings.database_path, checkpoints)
    if args.command == "ask":
        question = args.question or (
            f"Where does {args.claim_number} stand, and what evidence is still not verified?"
        )
        _print(
            desk.ask(
                actor_id=args.actor_id,
                question=question,
                request_id=f"req-{uuid.uuid4().hex[:12]}",  # the server issues it, once
                thread_id=f"{args.claim_number}:{args.actor_id}:{date.today().isoformat()}",
            )
        )
    else:
        _print(
            desk.review(
                draft_id=args.draft_id,
                reviewer_id=args.actor_id,
                decision=args.decision,
                reason=args.reason,
            )
        )


if __name__ == "__main__":
    main()
