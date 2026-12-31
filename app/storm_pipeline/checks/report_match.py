"""Step 13: the photo labels (stories, wall) against words matched in the report, in code."""

from __future__ import annotations

from app.storm_pipeline.checks import finding

STEP = "report_match"
STORIES = {
    "one-story": "one",
    "single-story": "one",
    "two-story": "two_or_more",
    "three-story": "two_or_more",
}
WALLS = {"brick": "brick", "siding": "siding"}
SAY = {"one": "one story", "two_or_more": "two or more stories"}


def check(state: dict) -> list:
    version = state.get("evidence_version", "")
    words = state.get("report_words", [])
    want_stories = next((STORIES[w] for w in words if w in STORIES), None)
    want_wall = next((WALLS[w] for w in words if w in WALLS), None)
    if not (want_stories or want_wall):
        return []
    said = " ".join(w for w in words if w in STORIES or w in WALLS)
    out = []
    for look in state.get("photo_looks", []):
        if look["view"] == "not_looked_at":
            continue
        differ = []
        if want_stories and look["stories"] not in ("unclear", want_stories):
            differ.append(SAY[look["stories"]])
        if want_wall and look["wall"] not in ("unclear", want_wall):
            differ.append(look["wall"])
        if differ:
            out.append(
                finding(
                    f"photo-vs-report:{look['photo_id']}",
                    "evidence",
                    STEP,
                    f"The report says {said}; {look['photo_id']} was labelled {', '.join(differ)}.",
                    look["photo_id"],
                    version,
                )
            )
    return out
