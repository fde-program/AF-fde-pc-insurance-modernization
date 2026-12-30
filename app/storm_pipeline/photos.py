"""The photo gate: the only place that loads a photo for a model (T28).

It wraps the client's storage.agent_photo, which hands back a masked copy's bytes only when
the file is in the masked folder and its SHA-256 is listed in agent_inputs.json. An original,
a changed copy or an unlisted photo raises NotAllowedForAgent. Bytes are never returned into
the graph state; callers use them inside one step and drop them.
"""

from __future__ import annotations

from pathlib import Path

from app.storm_pipeline.tools import storage

NotAllowedForAgent = storage.NotAllowedForAgent


def load_for_model(photo: str | Path, masked_dir: Path, expected_sha256: str | None = None):
    """A checked masked copy, or NotAllowedForAgent. Optionally pinned to the hash in the state."""
    checked = storage.agent_photo(photo, Path(masked_dir))
    if expected_sha256 is not None and checked.sha256 != expected_sha256:
        raise NotAllowedForAgent(f"{checked.photo_id} changed since this job loaded it")
    return checked


def masking_ran(masked_dir: Path) -> bool:
    return (Path(masked_dir) / storage.AGENT_INPUTS_NAME).exists()


def gate(photo_id: str, masked_sha256: str, masked_dir: Path) -> bool:
    """True when the photo may reach a model: listed, unchanged, inside the masked folder."""
    if not masked_sha256:
        return False
    try:
        load_for_model(photo_id, masked_dir, masked_sha256)
    except (NotAllowedForAgent, FileNotFoundError):
        return False
    return True
