"""Find what's still missing on a claim (ticket T14). Plain rules, no model.

Comparing a claim's status, evidence and frozen coverage is a fixed check, so it lives in code:
it is cheap, gives the same answer every time and is fully testable. The model only words the
next-step note later (T15), from this result.

This module only reads the values it is given. It never changes a claim, evidence, history or
a payment, and it reads coverage only through ``coverage_view``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain import ClaimStatus, EvidenceStatus
from app.legacy.coverage import UnknownCoverageShape, coverage_view

# A decision review needs two verified evidence records (see app/domain.py and the services).
VERIFIED_NEEDED = 2

DECIDED = frozenset({ClaimStatus.APPROVED, ClaimStatus.DENIED})

# The client's exact wording for a limit or deductible that never came over (claim 250902).
NOT_MIGRATED_DWELLING = (
    "The dwelling limit never came over from the old system, so it can't be shown."
)
NOT_MIGRATED_DEDUCTIBLE = (
    "The deductible never came over from the old system, so it can't be shown."
)


COVERAGE_UNREADABLE = "The coverage on file can't be read here. Check the paper policy."
STATUS_UNKNOWN = "The claim status isn't one the desk knows. Check it by hand."
EVIDENCE_UNKNOWN = "An evidence record has a status the desk doesn't know. Check it by hand."


@dataclass(frozen=True, slots=True)
class MissingItem:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class GapCheck:
    claim_number: str
    status: str
    decided: bool
    items: tuple[MissingItem, ...]

    @property
    def nothing_missing(self) -> bool:
        return not self.decided and not self.items


def _coverage_items(raw_snapshot: str | Mapping[str, Any]) -> list[MissingItem]:
    try:
        raw = json.loads(raw_snapshot) if isinstance(raw_snapshot, str) else dict(raw_snapshot)
        view = coverage_view(raw)
    except (UnknownCoverageShape, ValueError, TypeError):  # bad JSON or a shape we don't know
        return [MissingItem("coverage_unreadable", COVERAGE_UNREADABLE)]
    if not view.lines and not view.deductibles:  # nothing on file is not "nothing missing"
        return [MissingItem("coverage_unreadable", COVERAGE_UNREADABLE)]
    items = []
    for line in view.lines:
        if line.amount_usd is None:
            if line.code.upper() == "DWEL":
                message = NOT_MIGRATED_DWELLING
            else:
                message = (
                    f"The {line.label.lower()} limit never came over from the old system, "
                    "so it can't be shown."
                )
            items.append(MissingItem("limit_not_migrated", message))
    for deductible in view.deductibles:
        if deductible.amount_usd is None:
            items.append(MissingItem("deductible_not_migrated", NOT_MIGRATED_DEDUCTIBLE))
    return items


def not_migrated_messages(raw_snapshot: str | Mapping[str, Any]) -> list[str]:
    """The client's exact sentences for values that never came over, for any claim (T18)."""
    return [
        item.message
        for item in _coverage_items(raw_snapshot)
        if item.code in ("limit_not_migrated", "deductible_not_migrated")
    ]


def find_missing(claim: Mapping[str, Any], evidence: Sequence[Mapping[str, Any]]) -> GapCheck:
    """Return what's missing on one claim, most important first.

    ``claim`` needs ``claim_number``, ``status`` and ``coverage_snapshot_json``; each evidence
    record needs ``status``. A decided claim is reported as decided, with nothing missing.
    """
    number = str(claim["claim_number"])
    try:
        status = ClaimStatus(claim["status"])
    except ValueError:  # a status added after these rules: say so, never guess
        return GapCheck(
            number, str(claim["status"]), False, (MissingItem("status_unknown", STATUS_UNKNOWN),)
        )
    if status in DECIDED:
        return GapCheck(number, status.value, decided=True, items=())

    statuses = []
    unknown_evidence = False
    for record in evidence:
        try:
            statuses.append(EvidenceStatus(record["status"]))
        except ValueError:
            unknown_evidence = True
    verified = statuses.count(EvidenceStatus.VERIFIED)
    waiting = statuses.count(EvidenceStatus.RECEIVED)

    items: list[MissingItem] = []
    if not statuses or verified + waiting == 0:
        items.append(MissingItem("no_evidence", "No usable evidence has been added yet."))
    if waiting:
        noun = "record is" if waiting == 1 else "records are"
        items.append(
            MissingItem(
                "evidence_not_verified", f"{waiting} evidence {noun} waiting to be verified."
            )
        )
    if verified < VERIFIED_NEEDED:
        short = VERIFIED_NEEDED - verified
        noun = "record" if short == 1 else "records"
        items.append(
            MissingItem(
                "needs_verified_evidence",
                f"A decision review needs {short} more verified evidence {noun}.",
            )
        )
    if unknown_evidence:
        items.append(MissingItem("evidence_status_unknown", EVIDENCE_UNKNOWN))
    items.extend(_coverage_items(claim["coverage_snapshot_json"]))
    return GapCheck(number, status.value, decided=False, items=tuple(items))
