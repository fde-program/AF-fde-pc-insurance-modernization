"""Replay a storm morning through the storm review, then drop one photo in live (T36).

    uv run python -m scripts.storm_replay              # model off: costs nothing, same every time
    uv run python -m scripts.storm_replay --no-wait    # don't pause before the live drop
    uv run python -m scripts.storm_replay --model      # real photo look (LOSS_DESK_AI=anthropic)
    uv run python -m scripts.storm_replay --out /tmp/x # store, runner DB and pages go there
    uv run python -m scripts.storm_replay --also RB-7832  # add claims past the first 12

The output folder is --out, default .local/storm/. With another folder, the pipeline store, the
runner/report database and the pages all go in it (the masked photos are still read from
.local/storm/masked/).

Load the claims first: uv run python -m scripts.claims_set load && ... storm. Uses
.local/storm/ (masked copies from tools/storm/mask_photos.py). Run it again: nothing new is
queued and no finding is written twice.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from app.config import PROJECT_ROOT
from app.storm_pipeline import morning_list, replay
from app.storm_pipeline.config import AI_SETTING, deps_from_env
from app.storm_pipeline.runner import run_queue

DEFAULT_OUT = PROJECT_ROOT / ".local" / "storm"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--no-wait", action="store_true")
    parser.add_argument("--model", action="store_true", help="use the real model (costs money)")
    parser.add_argument("--drop", default=replay.LIVE_REPLY, help="the reply to drop in live")
    parser.add_argument("--out", help="output folder; default .local/storm/")
    parser.add_argument("--also", nargs="*", default=[], help="more storm claims to replay")
    args = parser.parse_args(argv)
    if not args.model:
        os.environ[AI_SETTING] = "off"
    deps = deps_from_env()
    out = Path(args.out or DEFAULT_OUT)
    if out.resolve() != DEFAULT_OUT.resolve():
        out.mkdir(parents=True, exist_ok=True)
        deps.store_path, deps.report_db = out / "pipeline.sqlite", out / "storm.sqlite"
        deps.outbox_dir = out / "outbox"
    before = len(replay.summary_lines(deps))
    claims = (*replay.FIRST_12, *(c for c in args.also if c not in replay.FIRST_12))
    queued = len(replay.queue_morning(deps, claims) if args.also else replay.queue_morning(deps))
    print(f"Queued {queued} new jobs for {len(claims)} storm claims.")
    run_queue(deps)
    for line in replay.summary_lines(deps)[before:]:
        print(line)
    if not args.no_wait:
        input(f"\nPress Enter to drop in the live reply {args.drop} ...")
    try:
        job = replay.drop(deps, args.drop)
    except replay.NotLoaded as error:
        print(error)
        return 1
    run_queue(deps)
    if job:
        print("\nLive drop:")
        print("\n".join(replay.summary_lines(deps, [job])))
    print("\nMorning list (safety first, then held claims, then the rest):")
    for line in morning_list.lines(deps):
        print(f"  {line}")
    print("\nEach photo (judged by code, by the model, or sent to a person):")
    for line in replay.photo_lines(deps):
        print(f"  {line}")
    pages = replay.render_pages(deps, claims, out / "pages")
    print(f"\nAdjuster pages (read-only): {pages[0].parent}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
