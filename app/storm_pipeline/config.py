"""Where the storm review reads and writes, its limits, and which model (if any) it may call."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import FIXTURES_DIR, PROJECT_ROOT, Settings
from app.storm_pipeline.tools import storage

STORM_DATE = "2026-10-29"
STORE_PATH = PROJECT_ROOT / ".local" / "storm" / "pipeline.sqlite"
PHOTO_FACTS = PROJECT_ROOT / ".local" / "storm" / "photo_facts.json"
# The desk's existing AI setting (named in .env.example): "bedrock" turns the photo look on.
AI_SETTING = "LOSS_DESK_AI"


@dataclass(frozen=True)
class Limits:
    photos_per_run: int = 4  # the rest are listed for a person, none sent to a model
    calls_per_photo: int = 1  # one cheap call; unclear goes to a person (second look is backlog)
    tokens_per_claim: int = 20_000  # the runner's --cap-tokens is set the same
    tokens_per_look_estimate: int = 2_000  # before any call is measured on this claim
    recursion_limit: int = 25
    max_concurrency: int = 4
    model_tries: int = 2  # slow, throttled or 5xx only
    new_policy_days: int = 30


@dataclass(frozen=True)
class RequestLimits:
    """T37's limits on requests sent to a customer, in one place. Bea set them on 28 Dec: at most
    one request a day per claim and three in all for the claim; after that an adjuster takes
    over. The other limits are working assumptions: change them here."""

    per_claim_per_day: int = 1
    same_item_hours: int = 48
    per_claim_total: int = 3
    quiet_from_hour: int = 20  # 8 PM local: nothing is sent from here ...
    quiet_until_hour: int = 8  # ... until 8 AM local
    timezone: str = "America/Detroit"  # the desk's local time


OUTBOX_DIR = PROJECT_ROOT / ".local" / "storm" / "outbox"  # no real customer channel this week
PIPELINE_ACTOR = "storm.pipeline"  # the system account every send is recorded under


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass
class Deps:
    fixtures: Path = FIXTURES_DIR / "claims_set"
    masked_dir: Path = storage.MASKED_DIR
    photo_facts: Path = PHOTO_FACTS
    app_db: Path | None = None  # the desk's database, read-only; None = don't look claims up
    store_path: Path = STORE_PATH
    report_db: Path = storage.STORM_DB  # report.py's and the runner's file
    model: Any = None  # PhotoModel for the cheap look; None = the no-model path
    second_model: Any = None  # PhotoModel for the second look when the first isn't sure; None =
    # a photo the first look isn't sure of goes straight to a person
    limits: Limits = field(default_factory=Limits)
    record_runner_usage: bool = True  # tell job_runner about calls it can't meter itself
    trust_file: Path = field(default_factory=lambda: _trust_file())  # labels set on known answers
    outbox_dir: Path = OUTBOX_DIR
    request_limits: RequestLimits = field(default_factory=RequestLimits)
    clock: Callable[[], datetime] = _now  # tests set the time of day
    fault: Callable[[str], None] | None = None  # tests only: raise inside a named step

    def hit(self, where: str) -> None:
        if self.fault is not None:
            self.fault(where)


def _trust_file() -> Path:
    from app.storm_pipeline.photo_look import TRUST_FILE

    return TRUST_FILE


def deps_from_env() -> Deps:
    """What the runner gets: the real files, the desk's database, and the model only if asked.

    LOSS_DESK_AI=anthropic turns the photo look on through the FDE gateway's Anthropic route
    (Claude Haiku 5.5, FDE_GATEWAY_BASE_URL and FDE_GATEWAY_KEY), with Claude Sonnet 5.5 as the
    second look when Haiku isn't sure. LOSS_DESK_AI=bedrock turns it on,
    with BEDROCK_MODEL_ID (default Nova Lite)
    through the desk's LLM client. A model with no price is refused: no model, code checks only.
    """
    model = second = None
    mode = os.environ.get(AI_SETTING, "off").strip().lower()
    if mode == "anthropic":  # photos through the FDE gateway's Anthropic route (T30)
        from app.storm_pipeline.photo_look import (
            SECOND_LOOK_MODEL,
            AnthropicPhotoModel,
            PhotoModelError,
        )

        try:
            model = AnthropicPhotoModel()
            second = AnthropicPhotoModel(
                model=SECOND_LOOK_MODEL
            )  # Haiku, then Sonnet, then a person
        except PhotoModelError:
            model = second = None
    elif mode == "bedrock":
        from app.storm_pipeline.photo_look import BedrockPhotoModel, PhotoModelError

        try:
            model = BedrockPhotoModel()
        except PhotoModelError:
            model = None
    return Deps(app_db=Settings.from_env().database_path, model=model, second_model=second)
