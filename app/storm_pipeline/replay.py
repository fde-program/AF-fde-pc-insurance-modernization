"""A storm morning replayed through the graph, with one photo held back to drop in live (T36).

Queues the first 12 claims' events in time order through the client's runner: each report
(by received_on), each paper (by arrives_on), the customer replies, and one wake-up per claim.
The reply carrying the live photo is held back until drop() is called. Output lines carry
submission ids, event kinds, node names, counts and tokens only.
"""

from __future__ import annotations

import html
from pathlib import Path

from app.storm_pipeline import events, facts, morning_list, photo_quality
from app.storm_pipeline.config import Deps
from app.storm_pipeline.lookup import claim_for_submission
from app.storm_pipeline.runner import final_state, make_runner, run_queue
from app.storm_pipeline.tools import job_runner, report

FIRST_12 = tuple(f"RB-78{n:02d}" for n in range(1, 13))
LIVE_REPLY = "RB-7811:after-1"  # P25, the siding: answers the "too dark" request
HELD_BACK = ("RB-7811:after-1", "RB-7811:after-2")  # after-2 follows the live one
WAKE_DAY = "2026-11-06"


def queue_morning(deps: Deps, claims=FIRST_12, held_back=HELD_BACK) -> list[int]:
    files = facts.storm_files(deps.fixtures)
    timeline = []
    for claim in claims:
        received = files["intake"].get(claim, {}).get("received_on") or "2026-10-30"
        timeline.append((received, 0, "report", claim, None))
    for doc in files["documents"]:
        if doc["submission_id"] in claims:
            timeline.append((doc["arrives_on"], 1, "paper", doc["submission_id"], doc))
    timeline.sort(key=lambda row: (row[0], row[1], row[3]))
    added = []
    for when, _, kind, claim, doc in timeline:
        if kind == "report":
            job = events.enqueue_report(claim, when, deps.report_db)
        else:
            job = events.enqueue_paper(claim, doc["document_id"], when, deps.report_db)
        added.append(job)
    for reply_id, row in files["replies"].items():
        if row["claim"] in claims and reply_id not in held_back:
            added.append(_queue_reply(deps, reply_id, row))
    for claim in claims:
        added.append(job_runner.enqueue_wake(claim, WAKE_DAY, db=deps.report_db))
    return [job for job in added if job]


def _queue_reply(deps: Deps, reply_id: str, row: dict) -> int | None:
    return job_runner.enqueue_reply(
        row["claim"], reply_id, row.get("text", ""), row.get("attach"), db=deps.report_db
    )


class NotLoaded(LookupError):
    pass


def drop(deps: Deps, reply_id: str = LIVE_REPLY) -> int | None:
    """Queue the held-back reply (and so its photo). Refused for a claim that isn't loaded."""
    files = facts.storm_files(deps.fixtures)
    row = files["replies"].get(reply_id)
    claim = row["claim"] if row else reply_id.split(":", 1)[0]
    loaded = row is not None and claim in files["reports"]
    if loaded and deps.app_db is not None:
        loaded = claim_for_submission(deps.app_db, claim).status == "found"
    if not loaded:
        raise NotLoaded(f"{claim}: claim not loaded")
    return _queue_reply(deps, reply_id, row)


def summary_lines(deps: Deps, job_ids: list[int] | None = None) -> list[str]:
    runner = make_runner(deps)
    try:
        rows = runner.conn.execute(
            "SELECT id, claim, event_kind, status FROM storm_jobs ORDER BY id"
        ).fetchall()
        lines = []
        for row in rows:
            if job_ids is not None and row["id"] not in job_ids:
                continue
            state = final_state(runner, row["id"])
            steps = [s.split(":", 1)[0] for s in state.get("steps_ran", [])]
            looks = steps.count("photo_look")
            shown = [s for s in dict.fromkeys(steps) if s != "photo_look"]
            if looks:
                shown.insert(shown.index("photo_facts") + 1, f"photo_look x{looks}")
            lines.append(
                f"job {row['id']:>3} {row['claim']} {row['event_kind']:<6} {row['status']:<7}"
                f" findings={len(state.get('findings', []))}"
                f" calls={state.get('model_calls', 0)} tokens={state.get('tokens_used', 0)}"
                f" | {' > '.join(shown)}"
            )
        return lines
    finally:
        runner.close()


def photo_lines(deps: Deps) -> list[str]:
    """Per photo, from each claim's latest full check: judged by code, by the model, or sent to
    a person, and why (Frank, 28 Dec). Ids and fixed reasons only."""
    runner = make_runner(deps)
    try:
        rows = runner.conn.execute("SELECT id, claim FROM storm_jobs ORDER BY id").fetchall()
        latest: dict[str, dict] = {}
        for row in rows:
            state = final_state(runner, row["id"])
            if "complete" in state.get("steps_ran", []):
                latest[row["claim"]] = state
        return [
            f"{claim} {pid} {line}"
            for claim in sorted(latest)
            for pid, line in photo_quality.route_lines(latest[claim])
        ]
    finally:
        runner.close()


def run_replay(deps: Deps) -> dict:
    queue_morning(deps)
    return run_queue(deps)


def render_pages(deps: Deps, claims, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    top = morning_list.top_lines(deps)
    written = []
    for claim in claims:
        target = out_dir / f"{claim}.html"
        report.main(
            [
                "--db",
                str(deps.report_db),
                "render",
                "--claim",
                claim,
                "--out",
                str(target),
                "--masked",
                str(deps.masked_dir),
            ]
        )
        if top.get(claim):
            _put_on_top(target, top[claim])
        written.append(target)
    return written


def _put_on_top(page: Path, lines: list[str]) -> None:
    """Safety first, then the hold, right under the claim's heading (Frank, 28 Dec)."""
    body = "".join(f'<p class="note"><strong>{html.escape(x)}</strong></p>\n' for x in lines)
    text = page.read_text(encoding="utf-8")
    page.write_text(text.replace("</h1>\n", f"</h1>\n{body}", 1), encoding="utf-8")
