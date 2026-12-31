"""Event keys the client's runner doesn't have helpers for: a report and a paper (T27).

They go through the runner's generic enqueue(), so UNIQUE(claim, event_key) still means the
same evidence never runs twice.
"""

from __future__ import annotations

from pathlib import Path

from app.storm_pipeline.tools import job_runner


def report_key(submission_id: str) -> str:
    return f"report:{submission_id}"


def paper_key(document_id: str) -> str:
    return f"paper:{document_id}"


def enqueue_report(submission_id: str, received_on: str | None, db: Path) -> int | None:
    payload = {"as_of": received_on} if received_on else {}
    return job_runner.enqueue(submission_id, "report", report_key(submission_id), payload, db)


def enqueue_paper(submission_id: str, document_id: str, arrives_on: str | None, db: Path):
    payload = {"document_id": document_id, "as_of": arrives_on}
    return job_runner.enqueue(submission_id, "paper", paper_key(document_id), payload, db)


def clean_input(job: dict) -> dict:
    """The runner's job input without reply text or file paths: they never enter the state."""
    data = job_runner.default_input(job)
    payload = dict(data.get("payload") or {})
    for key in ("text", "path"):
        payload.pop(key, None)
    data["payload"] = payload
    return data
