"""Versioned prompt library (Week 1 Day 5).

Each prompt the app sends has an id like ``evidence-summary/v2``. The registry pins a SHA-256
fingerprint of every part the model sees (system prompt, example, scaffold, schema). If someone
edits the prompt text without bumping the version, ``tests/test_prompt_library.py`` fails, so a
version id always means one exact prompt. Change log and eval results: ``prompts/README.md``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from app.modernization import evidence_prompt


@dataclass(frozen=True, slots=True)
class PromptEntry:
    prompt_id: str
    owner: str
    model_tested: str
    schema_file: str
    fingerprint: str  # sha256 of the parts below, pinned at release
    status: str  # live | retired


LIBRARY: dict[str, PromptEntry] = {
    "evidence-summary/v1": PromptEntry(
        "evidence-summary/v1",
        "loss-desk",
        "us.amazon.nova-lite-v1:0",
        "prompts/evidence_summary/schema.v1.json",
        "retired: text lives in git history (commit 6419d7a)",
        "retired",
    ),
    "evidence-summary/v2": PromptEntry(
        "evidence-summary/v2",
        "loss-desk",
        "us.amazon.nova-lite-v1:0",
        "prompts/evidence_summary/schema.v2.json",
        "583caa837872e085a3df9049a755ad13ec35408d3a45bac075b49e7d3d680a91",
        "live",
    ),
}


def current_fingerprint() -> str:
    """Fingerprint of the evidence-summary prompt exactly as the code builds it today."""
    parts = [
        evidence_prompt.SYSTEM_PROMPT,
        evidence_prompt.FEW_SHOT_INPUT,
        json.dumps(evidence_prompt.FEW_SHOT_OUTPUT, sort_keys=True),
        evidence_prompt.REASONING_SCAFFOLD,
        json.dumps(evidence_prompt.OUTPUT_SCHEMA, sort_keys=True),
    ]
    return hashlib.sha256("\n\x1e\n".join(parts).encode("utf-8")).hexdigest()


def live_entry(prompt_id: str) -> PromptEntry:
    entry = LIBRARY.get(prompt_id)
    if entry is None or entry.status != "live":
        raise KeyError(f"{prompt_id} is not a live prompt in the library")
    return entry
