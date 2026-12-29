"""T30 (Frank, 28 Dec): photo quality judged by plain code on the masked copy, no model.

The FDE gateway takes no images, so no label can be checked on known answers yet. Code can
still catch a photo nobody can read, before an adjuster opens the file: too dark, too blurry,
too small, or the same picture twice on one claim. A photo that fails gets a plain reason and
can drive the missing-item request (T37, within its limits). A photo that passes still goes to
a person for the damage question; it is never "trusted" without a checked model.

Cutoffs, set on the 83 masked fixture photos and the hand labels in
tests/fixtures/storm/known_answers.json (see tests/test_storm_photo_quality.py):

- too dark: mean brightness under 50 (0-255). STORM-11-P24 is 35.6, labelled too dark; the
  next darkest of the 83 is 68.9.
- too blurry: variance of the edge image (Pillow FIND_EDGES, the 2-pixel frame cropped so the
  picture's own border isn't counted as an edge) under 10. The lowest of the 83 are
  STORM-09-P19 at 15.9 and STORM-11-P26 at 19.1 (labelled shows_other_damage: readable); P24
  is 26.6 (caught first as too dark). A readable photo blurred by 6 pixels drops to about 7
  (tests). So no fixture photo is caught as blurry.
- too small: shorter side under 240 pixels. The smallest fixture is 1200 x 307; none is caught.
- same picture: identical masked bytes as an earlier photo on the same claim.

Only the masked copy is read (photos.load_for_model goes through storage.agent_photo).
"""

from __future__ import annotations

import io
from dataclasses import dataclass

DARK_CUTOFF = 50.0
BLUR_CUTOFF = 10.0
MIN_SIDE = 240

REASONS = {
    "too_dark": "photo too dark to see the damage",
    "blurry": "photo too blurry to see the damage",
    "too_small": "photo too small to see the damage",
    "same_picture": "the same picture as {other} on this claim",
}
CODE_REASONS = tuple(REASONS[k] for k in ("too_dark", "blurry", "too_small"))
PASSED = "the photo is clear enough to read; whether it shows the damage is for the adjuster"
# The view a code-judged photo is given, so the file check asks for the right thing.
VIEW = {"too_dark": "too_dark_or_blurred", "blurry": "too_dark_or_blurred"}


@dataclass(frozen=True)
class Measures:
    brightness: float
    edge_variance: float
    width: int
    height: int


@dataclass(frozen=True)
class Failed:
    code: str
    reason: str


def measure(data: bytes) -> Measures:
    from PIL import Image, ImageFilter, ImageStat

    with Image.open(io.BytesIO(data)) as image:
        grey = image.convert("L")
        width, height = image.size
        edges = grey.filter(ImageFilter.FIND_EDGES)
        if width > 8 and height > 8:
            edges = edges.crop((2, 2, width - 2, height - 2))  # the frame isn't an edge
        return Measures(
            brightness=float(ImageStat.Stat(grey).mean[0]),
            edge_variance=float(ImageStat.Stat(edges).var[0]),
            width=width,
            height=height,
        )


def check(data: bytes) -> Failed | None:
    """The first quality problem, in a fixed order, or None if the photo can be read."""
    m = measure(data)
    if m.brightness < DARK_CUTOFF:
        return Failed("too_dark", REASONS["too_dark"])
    if m.edge_variance < BLUR_CUTOFF:
        return Failed("blurry", REASONS["blurry"])
    if min(m.width, m.height) < MIN_SIDE:
        return Failed("too_small", REASONS["too_small"])
    return None


def same_picture(other: str) -> Failed:
    return Failed("same_picture", REASONS["same_picture"].format(other=other))


def code_judged(look: dict) -> bool:
    return look.get("tier") == "none" and look.get("view") not in ("not_looked_at", None)


def code_reason(look: dict) -> str:
    """A code-judged look's reason; looks saved before reasons were kept were dark checks."""
    return look.get("why_not") or REASONS["too_dark"]


def route_line(photo_id: str, look: dict | None, held_back: set[str], over_cap: set[str]) -> str:
    """Frank's plain line for one photo: judged by code, judged by the model, or a person."""
    if photo_id in held_back:
        return "went to a person: not checked for private details, so nothing reads it"
    if photo_id in over_cap:
        return "went to a person: more photos than one run checks"
    if look is None:
        return f"went to a person: {PASSED}"
    if code_judged(look):
        return f"judged by code: {code_reason(look)}"
    view = look.get("view")
    if look.get("tier") == "cheap" and view not in ("unclear", "not_looked_at"):
        return "judged by the model (its labels are checked on known answers)"
    if look.get("tier") == "strong" and view not in ("unclear", "not_looked_at"):
        return "judged by the stronger model (the first model wasn't sure)"
    if view == "unclear" and look.get("tier") == "strong":
        return "went to a person: both models were unsure"
    if view == "unclear":
        return "went to a person: the model was unsure"
    why = look.get("why_not") or ""
    if why in ("model off", "labels not yet checked on known answers", ""):
        return f"went to a person: {PASSED}"
    return f"went to a person: {PASSED} ({why})"


def route_lines(state: dict) -> list[tuple[str, str]]:
    looks = {look["photo_id"]: look for look in state.get("photo_looks", [])}
    held = set(state.get("unmasked") or [])
    over = set(state.get("over_cap") or [])
    return [
        (p["photo_id"], route_line(p["photo_id"], looks.get(p["photo_id"]), held, over))
        for p in state.get("photos", [])
    ]
