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
            day = datetime.fromisoformat(text)
            return f"{day:%b} {day.day}, {day.year}"
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    m = moment.astimezone(UTC)
    hour = m.hour % 12 or 12  # portable: no %-I, which Windows strftime doesn't support
    return f"{m:%b} {m.day}, {m.year}, {hour}:{m:%M} {m:%p} UTC"
