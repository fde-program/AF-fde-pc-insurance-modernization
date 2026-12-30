"""Step 15: too much for the machine. Fixed limits send the claim to a person (T33)."""

from __future__ import annotations

from app.storm_pipeline.config import Limits
from app.storm_pipeline.state import NeedsPerson


def reasons(state: dict, limits: Limits) -> list[NeedsPerson]:
    out: list[NeedsPerson] = []
    over = state.get("over_cap") or []
    if over:
        out.append(
            NeedsPerson(
                id="over-cap",
                text=f"Needs a person: {len(over)} photo(s) not sent to the AI (limit"
                f" {limits.photos_per_run} per run): {', '.join(over)}.",
            )
        )
    if any(look.get("why_not") == "over budget" for look in state.get("photo_looks", [])):
        out.append(
            NeedsPerson(
                id="over-budget",
                text=f"Needs a person: over budget ({limits.tokens_per_claim:,} tokens per claim)."
                " No more AI calls for this claim.",
            )
        )
    if state.get("reported_part") == "other":
        out.append(NeedsPerson(id="part", text="Part not recognised; check by hand."))
    unmasked = state.get("unmasked") or []
    if unmasked:
        out.append(
            NeedsPerson(
                id="not-masked",
                text="Needs a person: photo(s) not checked for private details, never sent to"
                f" the AI: {', '.join(sorted(set(unmasked)))}.",
            )
        )
    return out
