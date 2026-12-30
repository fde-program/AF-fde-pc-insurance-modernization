"""Shared helpers for the Week 4 storm tests: temp folders, masked copies, fake models.

Tests never rely on .local/: each session masks the first 12 claims' photos into a temp folder
with the client's own mask_photos.py, and each test gets its own store and storm file.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import threading
import time
from pathlib import Path

import pytest

from app.config import FIXTURES_DIR
from app.storm_pipeline import events
from app.storm_pipeline.config import Deps, Limits
from app.storm_pipeline.photo_look import ModelReply, TransientModelError
from app.storm_pipeline.runner import final_state, make_runner, run_queue
from app.storm_pipeline.tools import TOOLS_DIR, job_runner, report

sys.path.insert(0, str(TOOLS_DIR))
import mask_photos  # noqa: E402

SET = FIXTURES_DIR / "claims_set"
FIRST_12 = [f"RB-78{n:02d}" for n in range(1, 13)]
KNOWN = json.loads(
    (Path(__file__).parent / "fixtures" / "storm" / "known_answers.json").read_text()
)


def mask_into(
    root: Path, claims: list[str], masks_override: dict | None = None
) -> tuple[Path, Path]:
    """Mask the photos of these claims into root/masked; returns (masked_dir, facts_file)."""
    manifest = json.loads((SET / "photos" / "photos.manifest.json").read_text())["photos"]
    originals = root / "originals"
    originals.mkdir(parents=True, exist_ok=True)
    for row in manifest:
        if row["claim_submission"] in claims:
            shutil.copy(SET / "photos" / row["file"], originals / row["file"])
    masks = json.loads((SET / "photos" / "masks.json").read_text())
    if masks_override is not None:
        masks = masks_override
    masks_file = root / "masks.json"
    masks_file.write_text(json.dumps(masks))
    masked, facts = root / "masked", root / "photo_facts.json"
    mask_photos.mask_all(originals, masks_file, masked, facts)
    return masked, facts


@pytest.fixture(scope="session")
def masked12(tmp_path_factory):
    return mask_into(tmp_path_factory.mktemp("masked12"), FIRST_12)


TRUST_ALL = Path(__file__).parent / "fixtures" / "storm" / "trust_all_labels.json"


def make_deps(tmp_path: Path, masked: tuple[Path, Path], **kw) -> Deps:
    masked_dir, facts = masked
    return Deps(
        masked_dir=masked_dir,
        photo_facts=facts,
        store_path=tmp_path / "pipeline.sqlite",
        report_db=tmp_path / "storm.sqlite",
        **{"trust_file": TRUST_ALL, "outbox_dir": tmp_path / "outbox", **kw},
    )


def answer_for(photo_id: str, default: str = "unclear") -> dict:
    known = KNOWN.get(photo_id, {})
    return {
        "view": known.get("view", default),
        "long_standing_signs": known.get("long_standing_signs", "unclear"),
        "stories": known.get("stories", "unclear"),
        "wall": known.get("wall", "unclear"),
        "confidence": known.get("confidence", "high"),
    }


class FakeModel:
    """Answers by the masked copy's hash; records every prompt and image it was given."""

    metered_by_runner = False

    def __init__(
        self,
        masked_dir: Path,
        answers=None,
        tokens=(1800, 100),
        name="fake-lite",
        delay=0.0,
        fail_first=0,
        reply_text=None,
    ):
        listed = json.loads((Path(masked_dir) / "agent_inputs.json").read_text())
        self.by_sha = {sha: pid for pid, sha in listed.items()}
        self.answers = answers or {}
        self.tokens = tokens
        self.name = name
        self.delay = delay
        self.fail_first = fail_first
        self.reply_text = reply_text
        self.calls: list[dict] = []
        self.in_flight = self.max_in_flight = 0
        self.lock = threading.Lock()

    def look(self, prompt: str, image: bytes, media_type: str) -> ModelReply:
        pid = self.by_sha.get(hashlib.sha256(image).hexdigest(), "?")
        with self.lock:
            self.calls.append({"photo_id": pid, "prompt": prompt, "image": image})
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
            failing = self.fail_first > 0
            if failing:
                self.fail_first -= 1
        try:
            if self.delay:
                time.sleep(self.delay)
            if failing:
                raise TransientModelError("timed out")
            text = self.reply_text or json.dumps(self.answers.get(pid) or answer_for(pid))
            return ModelReply(text, *self.tokens)
        finally:
            with self.lock:
                self.in_flight -= 1

    def looked_at(self) -> list[str]:
        return [c["photo_id"] for c in self.calls]


def nodes(steps: list[str]) -> list[str]:
    """steps_ran with the photo id dropped: "photo_look:STORM-01-P01" -> "photo_look"."""
    return [s.split(":", 1)[0] for s in steps]


def queue_report(deps: Deps, claim: str, as_of: str | None = None):
    return events.enqueue_report(claim, as_of, deps.report_db)


def queue_photo(deps: Deps, claim: str, photo_id: str):
    return job_runner.enqueue_photo(claim, photo_id, db=deps.report_db, masked_dir=deps.masked_dir)


def queue_reply(deps: Deps, claim: str, n: int):
    replies = (SET / "storm" / "customer_replies.jsonl").read_text().splitlines()
    for line in replies:
        row = json.loads(line)
        if row["claim"] == claim and row["after_request"] == n:
            return job_runner.enqueue_reply(
                claim,
                f"{claim}:after-{n}",
                row.get("text", ""),
                row.get("attach"),
                db=deps.report_db,
            )
    raise KeyError((claim, n))


def run(deps: Deps):
    """Run the queue; returns (summary, {job_id: final state})."""
    runner = make_runner(deps)
    try:
        summary = run_queue(deps, runner)
        ids = [r["id"] for r in runner.conn.execute("SELECT id FROM storm_jobs ORDER BY id")]
        return summary, {i: final_state(runner, i) for i in ids}
    finally:
        runner.close()


def findings(deps: Deps, claim: str) -> dict[str, dict]:
    return {f["id"]: f for f in report.claim_view(claim, db=deps.report_db)["findings"]}


def job_rows(deps: Deps) -> list[dict]:
    return job_runner.status(deps.report_db)["jobs"]


__all__ = ["Limits"]


@pytest.fixture(scope="session")
def desk_db(tmp_path_factory):
    """A desk database with the claims set loaded and the first 12 storm reports replayed."""
    from app.config import Settings
    from app.seed import seed_database
    from scripts import claims_set

    root = tmp_path_factory.mktemp("desk")
    settings = Settings(database_path=root / "desk.db", outbox_ledger_path=root / "ledger.log")
    seed_database(settings.database_path)
    claims_set.load(settings, claims_set.DEFAULT_SET)
    claims_set.storm(settings, claims_set.DEFAULT_SET, "first", papers=False)
    return settings.database_path


def copy_db(src: Path, tmp_path: Path) -> Path:
    target = tmp_path / "desk-copy.db"
    shutil.copy(src, target)
    return target
