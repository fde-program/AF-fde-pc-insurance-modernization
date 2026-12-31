"""Step 6: dates and hashes from photo_facts.json, compared, never judged."""

from __future__ import annotations

from app.storm_pipeline.checks import finding, read_date

STEP = "photo_facts"


def check(state: dict) -> list:
    storm = read_date(state["storm_date"])
    version = state.get("evidence_version", "")
    out = []
    for photo in state.get("photos", []):
        pid = photo["photo_id"]
        taken = read_date(photo.get("taken_iso"))
        if taken is not None and taken < storm:
            out.append(
                finding(
                    f"photo-before-storm:{pid}",
                    "fraud_flag",
                    STEP,
                    f"{pid} was taken on {taken.isoformat()}, before the storm on "
                    f"{storm.isoformat()} (date from the photo file).",
                    pid,
                    version,
                )
            )
        for other in photo.get("same_file_on", []):
            claim, other_photo = other.split(" ", 1)
            out.append(
                finding(
                    f"same-photo-file:{pid}",
                    "fraud_flag",
                    STEP,
                    f"{pid} is the same file (same SHA-256) as {other_photo}, sent with {claim}.",
                    pid,
                    version,
                )
            )
    return out


def dark_finding(photo_id: str, version: str):
    return finding(
        f"photo-too-dark:{photo_id}",
        "evidence",
        STEP,
        f"{photo_id} is too dark to show anything (average brightness check, no AI call).",
        photo_id,
        version,
    )
