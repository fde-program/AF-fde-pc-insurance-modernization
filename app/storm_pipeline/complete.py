"""Step 9: is the file complete? What's missing, most important first (fixed rules, T29)."""

from __future__ import annotations

from app.storm_pipeline import photo_quality
from app.storm_pipeline.checks import finding
from app.storm_pipeline.photo_look import MISSING_NOT_LOOKED as NOT_LOOKED

STEP = "complete"
SHOWS_PART = ("shows_reported_damage", "shows_part_no_damage")
REPAIR_PAPERS = ("estimate", "invoice")
PAPER_ITEM = "an estimate or invoice for the repair"


def missing_items(state: dict) -> list[str]:
    part = state.get("reported_part", "other")
    phrase = state.get("part_phrase") or part
    photos = state.get("photos", [])
    looks = {look["photo_id"]: look for look in state.get("photo_looks", [])}
    views = [looks[p["photo_id"]]["view"] if p["photo_id"] in looks else None for p in photos]
    not_looked = any(v in (None, "not_looked_at") for v in views)
    items: list[str] = []
    if part != "other":
        if not photos:
            items.append(f"a photo of the {phrase}")
        elif not any(v in SHOWS_PART for v in views):
            judged = [looks.get(p["photo_id"]) for p in photos]
            by_code = all(look and photo_quality.code_judged(look) for look in judged)
            dark = photo_quality.REASONS["too_dark"]
            if not_looked:
                items.append(NOT_LOOKED)
            elif by_code and any(photo_quality.code_reason(look) != dark for look in judged):
                items.append(f"a clearer photo of the {phrase}")  # blurry, too small, repeated
            elif all(v == "too_dark_or_blurred" for v in views):
                items.append(f"a photo of the {phrase} in daylight")
            else:
                items.append(f"a photo that shows the {phrase}")
    if not any(p["kind"] in REPAIR_PAPERS for p in state.get("papers", [])):
        items.append(PAPER_ITEM)
    if not_looked and NOT_LOOKED not in items:
        items.append(NOT_LOOKED)
    return items


def check(state: dict) -> tuple[list[str], list]:
    items = missing_items(state)
    if items:
        text = "Missing, most important first: " + "; ".join(
            f"{n}) {item}" for n, item in enumerate(items, 1)
        )
    else:
        text = "Nothing is missing: a repair paper is on file and a photo shows the reported part."
    file_check = finding(
        "file-check", "evidence", STEP, text, "file", state.get("evidence_version", "")
    )
    return items, [file_check]
