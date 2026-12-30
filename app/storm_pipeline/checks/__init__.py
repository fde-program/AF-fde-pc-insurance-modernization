"""Plain-code checks (T31). Each writes findings with a stable id: check name + source id.

Facts only: no decision words, no quoting a customer's or a paper's text, and the word "fraud"
never appears in a finding (the report tool's `fraud_flag` kind is its own label).
"""

from __future__ import annotations

from datetime import date

from app.storm_pipeline.state import Finding


def finding(fid: str, kind: str, step: str, text: str, source: str, version: str) -> Finding:
    return Finding(id=fid, kind=kind, step=step, text=text, source=source, evidence_version=version)


def dollars(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def read_date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None
