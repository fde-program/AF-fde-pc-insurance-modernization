"""Display helpers for templates (T20): dates people can read, not raw ISO strings."""

from __future__ import annotations

from datetime import UTC, datetime


def when(value: object) -> str:
    """'2026-12-21T15:30:00Z' -> 'Dec 21, 2026, 3:30 PM UTC'; a bare date stays a date.

    Times are stored in UTC, so they are labelled UTC rather than guessed into a local zone.
    Anything that doesn't parse is shown as it is, never hidden.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        if len(text) == 10:
            return datetime.fromisoformat(text).strftime("%b %-d, %Y")
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).strftime("%b %-d, %Y, %-I:%M %p UTC")
