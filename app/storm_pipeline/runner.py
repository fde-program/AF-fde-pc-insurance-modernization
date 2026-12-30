"""Run the queue through the graph with the client's JobRunner, in the project's environment.

After the runner finishes, a job that failed for good puts "the background check couldn't
finish; look at it by hand" on its claim's page.
"""

from __future__ import annotations

from pathlib import Path

from app.storm_pipeline.config import Deps
from app.storm_pipeline.events import clean_input
from app.storm_pipeline.graph import build
from app.storm_pipeline.tools import job_runner
from app.storm_pipeline.write import mark_failed


def make_runner(deps: Deps, db: Path | None = None) -> job_runner.JobRunner:
    caps = job_runner.Caps(tokens=deps.limits.tokens_per_claim)
    return job_runner.JobRunner(
        lambda saver: build(saver, deps),
        db=db or deps.report_db,
        caps=caps,
        make_input=clean_input,
    )


def run_queue(deps: Deps, runner: job_runner.JobRunner | None = None) -> dict:
    own = runner is None
    runner = runner or make_runner(deps)
    try:
        summary = runner.run().as_dict()
        for job_id in summary["failed"]:
            row = runner.conn.execute(
                "SELECT claim FROM storm_jobs WHERE id = ?", (job_id,)
            ).fetchone()
            mark_failed(row["claim"], deps.report_db)
        return summary
    finally:
        if own:
            runner.close()


def final_state(runner: job_runner.JobRunner, job_id: int) -> dict:
    return runner.app.get_state({"configurable": {"thread_id": f"job-{job_id}"}}).values
