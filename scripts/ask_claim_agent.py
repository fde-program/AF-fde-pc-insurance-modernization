"""Stream one claim-agent run and print every turn (Week 3 Day 11).

    uv run --env-file .env python -m scripts.ask_claim_agent JVM-CL-260014
    uv run --env-file .env python -m scripts.ask_claim_agent JVM-CL-250902 --as maya.chen \
        --question "What coverage was frozen on JVM-CL-250902?"

Needs AWS_BEARER_TOKEN_BEDROCK in the environment (from .env; never printed). The person
asking is chosen here, standing in for the server's sign-in; the model can't change it.
"""

from __future__ import annotations

import argparse
import os

from app.config import Settings
from app.modernization.claim_agent import Asker, build_agent
from app.modernization.llm_client import KEY_ENV


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("claim_number")
    parser.add_argument("--as", dest="actor_id", default="eli.brooks")
    parser.add_argument("--question")
    args = parser.parse_args()
    if not os.environ.get(KEY_ENV):
        raise SystemExit(f"{KEY_ENV} is not set (run with --env-file .env).")
    question = args.question or (
        f"Where does {args.claim_number} stand, and what evidence is still not verified?"
    )
    agent = build_agent(Settings.from_env().database_path)
    for step in agent.stream(
        {"messages": [{"role": "user", "content": question}]},
        context=Asker(actor_id=args.actor_id),
        stream_mode="updates",
    ):
        for node, update in step.items():
            for message in (update or {}).get("messages", []):
                calls = getattr(message, "tool_calls", None)
                body = calls if calls else message.content
                print(f"[{node}] {body}")


if __name__ == "__main__":
    main()
