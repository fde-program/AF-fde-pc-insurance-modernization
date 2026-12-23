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


def audit_details(details: object) -> str:
    """An audit entry's details in plain words for auditors, not a raw dict.

    Known codes become their labels; anything else is shown as "key: value" so nothing is hidden.
    """
    if not isinstance(details, dict):
        return "" if details is None else str(details)
    from app.services.next_step_audit import REASONS  # here, not at the top: avoids a cycle

    parts = []
    for key, value in details.items():
        label = key.replace("_", " ").capitalize()
        if value is None:
            continue
        if key == "reason" and isinstance(value, str) and value in REASONS:
            value = REASONS[value]
        elif key == "missing_items" and isinstance(value, list):
            value = ", ".join(str(v).replace("_", " ") for v in value) or "none"
        elif isinstance(value, (list, tuple)):
            value = ", ".join(str(v) for v in value)
        elif isinstance(value, dict):
            value = "; ".join(f"{k.replace('_', ' ')} {v}" for k, v in value.items())
        parts.append(f"{label}: {value}")
    return ". ".join(parts)
