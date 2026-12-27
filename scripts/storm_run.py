"""Run the storm review queue in the project's environment (the runner's own script can't import
the app). Uses the client's JobRunner, Caps and queue from tools/storm/ as they are.

    uv run python -m scripts.storm_run run                 # run queued jobs (model off)
    uv run python -m scripts.storm_run report RB-7801      # queue a claim's first check
    uv run python -m scripts.storm_run paper RB-7833 JVM-EV-262218
    uv run python -m scripts.storm_run status

LOSS_DESK_AI=bedrock turns the photo look on (key from the environment, never a file).
"""

from __future__ import annotations

import argparse
import json
import sys

from app.storm_pipeline import events, facts
from app.storm_pipeline.config import deps_from_env
from app.storm_pipeline.runner import run_queue
from app.storm_pipeline.tools import job_runner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run")
    sub.add_parser("status")
    rep = sub.add_parser("report")
    rep.add_argument("claim")
    pap = sub.add_parser("paper")
    pap.add_argument("claim")
    pap.add_argument("document_id")
    args = parser.parse_args(argv)
    deps = deps_from_env()
    files = facts.storm_files(deps.fixtures)
    if args.command == "run":
        print(json.dumps(run_queue(deps)))
    elif args.command == "status":
        print(json.dumps(job_runner.status(deps.report_db), indent=1, default=str))
    elif args.command == "report":
        received = files["intake"].get(args.claim, {}).get("received_on")
        print(events.enqueue_report(args.claim, received, deps.report_db) or "already queued")
    else:
        doc = next(d for d in files["documents"] if d["document_id"] == args.document_id)
        job = events.enqueue_paper(args.claim, args.document_id, doc["arrives_on"], deps.report_db)
        print(job or "already queued")
    return 0


if __name__ == "__main__":
    sys.exit(main())
