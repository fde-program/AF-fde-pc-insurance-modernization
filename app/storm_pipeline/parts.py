"""Loss location -> location group -> part, in plain code (table in T29).

The 100 storm reports use 29 location values. Each maps to a location group. For an outside
wall, an attached garage or an inside room, the part comes from a fixed list of words in the
report's own description, matched here; the narrative never leaves this file. Anything we
don't recognise is "other", which goes to a person.

Same-part rule (T31's history checks): two claims are on the same part when their location
groups match. A free-text location ("Kitchen at insured property") is matched on its first words
against the same table; no match means "not compared", never a guess.
"""

from __future__ import annotations

import re

SIDES = ("Front", "Rear", "West", "East", "North", "South")
INSIDE_ROOMS = (
    "Bathroom",
    "Back bedroom",
    "Upstairs hall",
    "Kitchen",
    "Dining room",
    "Basement",
    "Laundry room",
    "Ground floor",
    "Family room",
    "Den",
)

# location value -> (group, fixed part or None when the words decide)
LOCATIONS: dict[str, tuple[str, str | None]] = {
    "Primary dwelling roof": ("roof", "roof"),
    "Rear porch roof": ("roof", "roof"),
    **{f"{side} fence line": ("fence", "fence") for side in SIDES},
    **{f"{side} elevation": ("outside wall", None) for side in SIDES},
    "Attached garage": ("garage", None),
    "Detached shed": ("outbuilding", "shed"),
    "Detached workshop": ("outbuilding", "workshop"),
    "Detached garage": ("outbuilding", "garage"),
    "Detached carport": ("outbuilding", "carport"),
    "Upper hall skylight": ("skylight", "skylight"),
    "Stairwell skylight": ("skylight", "skylight"),
    **{room: ("inside room", None) for room in INSIDE_ROOMS},
}

OUTSIDE_WALL_WORDS = (
    (r"window|glass", "window"),
    (r"siding|panels?\b", "siding"),
    (r"gutter|fascia|downspout", "gutters"),
)


def location_group(location: str) -> str:
    """The group for a storm location, or for a free-text one by its first words."""
    if location in LOCATIONS:
        return LOCATIONS[location][0]
    for known in sorted(LOCATIONS, key=len, reverse=True):
        if (location or "").lower().startswith(known.lower()):
            return LOCATIONS[known][0]
    return "other"


def reported_part(location: str, description: str) -> str:
    """The storm report's part label. An unknown location is "other": no guess."""
    if location not in LOCATIONS:
        return "other"
    group, part = LOCATIONS[location]
    if part is not None:
        return part
    words = (description or "").lower()
    if group == "outside wall":
        for pattern, label in OUTSIDE_WALL_WORDS:
            if re.search(pattern, words):
                return label
        return "outside wall"
    if group == "garage":
        return "garage door" if "door" in words else "garage"
    return "ceiling" if "ceiling" in words else "inside room"


def part_phrase(location: str, part: str) -> str:
    """Words for the customer draft: "west wall siding", "roof", "fence"."""
    side = re.match(r"(Front|Rear|East|West|North|South) elevation$", location or "")
    if side and part in ("siding", "window", "gutters"):
        return f"{side.group(1).lower()} wall {part}"
    return part


REPORT_WORDS = ("one-story", "single-story", "two-story", "three-story", "brick", "siding")


def report_words(description: str) -> list[str]:
    """Fixed words matched in the report, compared with the photo labels in our own code."""
    lowered = (description or "").lower()
    return [w for w in REPORT_WORDS if w in lowered]


def same_group(a: str, b: str) -> bool:
    return a == b and a != "other"
