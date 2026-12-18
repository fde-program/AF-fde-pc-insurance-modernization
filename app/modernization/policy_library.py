"""T9: what is really in the policy library.

Reads the policy document store (Markdown files), the Polaris extracts and the
desk's own policies and claims, and reports which policies have documents,
which have none and which are still unknown. It only reports: it never changes,
fixes or re-migrates a record.

The report carries ids, dates and counts only. Policyholder names, addresses
and claim narratives never leave this module.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from app.legacy.coverage import coverage_view
from app.legacy.polaris import RowError, parse_polaris_date

# Confirmed unknown by Agnes Mulvaney (records manager), 14 December 2026, until
# her team checks the store. Not missing, not complete: unknown.
UNKNOWN_POLICIES = frozenset({"JVM-HO-22118"})
UNKNOWN_TERM_YEARS = frozenset({2023, 2024})

HAS_DOCUMENTS = "has documents"
NO_DOCUMENT = "no document"
UNKNOWN = "unknown"

_HEADER = re.compile(r"^- \*\*(?P<key>[^*]+):\*\* (?P<value>.+)$")
_POLICY_NUMBER = re.compile(r"\| Policy number \| (?P<value>[^|]+?) \|")
_POLICY_PERIOD = re.compile(
    r"\| Policy period \| (?P<start>\d\d/\d\d/\d{4}) to (?P<end>\d\d/\d\d/\d{4})"
)
_EFFECTIVE = re.compile(r"effective (?P<date>\d\d/\d\d/\d{4})")


def _us_date(raw: str) -> date:
    return datetime.strptime(raw, "%m/%d/%Y").date()


@dataclass(frozen=True, slots=True)
class PolicyDocument:
    document_id: str
    policy_number: str
    term_start: date
    term_end: date
    replaces: str | None
    effective: date  # term start for an original; the amendment's effective date otherwise
    path: Path | None = None
    reason: str = ""


def parse_document(path: Path) -> PolicyDocument:
    text = path.read_text(encoding="utf-8")
    header: dict[str, str] = {}
    for line in text.splitlines():
        match = _HEADER.match(line)
        if match:
            header[match["key"]] = match["value"].strip()
    policy = _POLICY_NUMBER.search(text)
    period = _POLICY_PERIOD.search(text)
    if "Document" not in header or not policy or not period:
        raise ValueError(f"{path.name}: missing document id, policy number or policy period.")
    term_start = _us_date(period["start"])
    replaces = header.get("Replaces")
    effective = term_start
    if replaces:
        found = _EFFECTIVE.search(header.get("Reason for this version", ""))
        effective = _us_date(found["date"]) if found else _us_date(header["Declarations issued"])
    return PolicyDocument(
        document_id=header["Document"],
        policy_number=policy["value"].strip(),
        term_start=term_start,
        term_end=_us_date(period["end"]),
        replaces=replaces,
        effective=effective,
        path=path,
        reason=header.get("Reason for this version", ""),
    )


def load_documents(folders: Iterable[Path]) -> dict[str, list[PolicyDocument]]:
    """Policy number -> its documents, oldest first. The same document id twice counts once."""
    seen: dict[str, PolicyDocument] = {}
    for folder in folders:
        for path in sorted(folder.glob("JVM-DOC-*.md")):
            document = parse_document(path)
            seen.setdefault(document.document_id, document)
    by_policy: dict[str, list[PolicyDocument]] = {}
    for document in seen.values():
        by_policy.setdefault(document.policy_number, []).append(document)
    for documents in by_policy.values():
        documents.sort(key=lambda d: (d.term_start, d.effective))
    return by_policy


def in_force_until(document: PolicyDocument, documents: list[PolicyDocument]) -> date:
    """Last day the document applies: the day before a replacement takes effect, else term end."""
    replacements = [d.effective for d in documents if d.replaces == document.document_id]
    if replacements:
        return date.fromordinal(min(replacements).toordinal() - 1)
    return document.term_end


def document_in_force(documents: list[PolicyDocument], on: date) -> PolicyDocument | None:
    """The version in force on a date (Gareth, 14 December: use the loss-date version)."""
    for document in documents:
        if document.effective <= on <= in_force_until(document, documents):
            return document
    return None


def is_unknown_term(document: PolicyDocument) -> bool:
    return document.term_start.year in UNKNOWN_TERM_YEARS


@dataclass(slots=True)
class PolicyRow:
    policy_number: str
    sources: list[str]
    document_ids: list[str]
    status: str
    note: str = ""


@dataclass(slots=True)
class ClaimRow:
    claim_number: str
    policy_number: str
    loss_date: date
    coverage_generation: int
    lines_not_migrated: list[str]
    document_id: str | None
    status: str
    adjuster_sees: str


@dataclass(slots=True)
class LibraryReport:
    policies: list[PolicyRow] = field(default_factory=list)
    multi_document: list[tuple[str, list[tuple[str, date, date]]]] = field(default_factory=list)
    claims: list[ClaimRow] = field(default_factory=list)
    set_aside_rows: list[tuple[str, str, str]] = field(default_factory=list)
    unknown_term_documents: list[str] = field(default_factory=list)
    document_count: int = 0


def _extract_policies(extract_dir: Path) -> tuple[dict[str, list[str]], list[tuple[str, str, str]]]:
    seen: dict[str, list[str]] = {}
    set_aside: list[tuple[str, str, str]] = []
    for path in sorted(extract_dir.glob("extract_*.psv")):
        for line in path.read_text(encoding="utf-8").splitlines():
            fields = line.split("|")
            if fields[0] != "P" or len(fields) < 6:
                continue
            seen.setdefault(fields[1], []).append(path.stem)
            try:
                parse_polaris_date(fields[4])
                parse_polaris_date(fields[5])
            except RowError as exc:
                set_aside.append((path.stem, fields[1], str(exc)))
    return seen, set_aside


def _policy_status(policy_number: str, documents: list[PolicyDocument]) -> tuple[str, str]:
    if policy_number in UNKNOWN_POLICIES:
        return UNKNOWN, "Agnes's team is checking the store; not confirmed missing."
    if not documents:
        return NO_DOCUMENT, "No document in the store sample."
    if all(is_unknown_term(d) for d in documents):
        return UNKNOWN, "Only 2023/2024 terms; Agnes's team is checking older terms."
    return HAS_DOCUMENTS, ""


def build_report(
    connection: sqlite3.Connection, extract_dir: Path, document_folders: Iterable[Path]
) -> LibraryReport:
    library = load_documents(document_folders)
    extract_policies, set_aside = _extract_policies(extract_dir)
    desk_policies = {
        row["policy_number"] for row in connection.execute("SELECT policy_number FROM policies")
    }

    report = LibraryReport(set_aside_rows=set_aside)
    report.document_count = sum(len(docs) for docs in library.values())
    report.unknown_term_documents = sorted(
        d.document_id for docs in library.values() for d in docs if is_unknown_term(d)
    )

    for policy_number in sorted(desk_policies | set(extract_policies)):
        sources = (["desk"] if policy_number in desk_policies else []) + sorted(
            set(extract_policies.get(policy_number, []))
        )
        documents = library.get(policy_number, [])
        status, note = _policy_status(policy_number, documents)
        report.policies.append(
            PolicyRow(policy_number, sources, [d.document_id for d in documents], status, note)
        )

    for policy_number, documents in sorted(library.items()):
        if len(documents) > 1:
            report.multi_document.append(
                (
                    policy_number,
                    [(d.document_id, d.effective, in_force_until(d, documents)) for d in documents],
                )
            )

    rows = connection.execute(
        "SELECT c.claim_number, c.incident_date, c.coverage_snapshot_json, p.policy_number "
        "FROM claims c JOIN policies p ON p.id = c.policy_id ORDER BY c.claim_number"
    )
    for row in rows:
        report.claims.append(_claim_row(row, library))
    return report


def _claim_row(row: sqlite3.Row, library: dict[str, list[PolicyDocument]]) -> ClaimRow:
    view = coverage_view(json.loads(row["coverage_snapshot_json"]))
    not_migrated = [
        line.label for line in (*view.lines, *view.deductibles) if line.amount_usd is None
    ]
    loss_date = date.fromisoformat(row["incident_date"][:10])
    policy_number = row["policy_number"]
    documents = library.get(policy_number, [])
    status, _ = _policy_status(policy_number, documents)
    document = document_in_force(documents, loss_date) if status != UNKNOWN else None

    if status == UNKNOWN:
        sees = "Documents unknown: the search says so and returns no passage."
    elif document is None:
        sees = "No document in force on the loss date: the search says so and returns no passage."
        status = NO_DOCUMENT
    elif is_unknown_term(document):
        sees = "Only a 2023/2024 document, unconfirmed: the search says so and returns no passage."
        status = UNKNOWN
    else:
        sees = f"Wording from {document.document_id}, the version in force on the loss date."
    if not_migrated:
        missing = ", ".join(not_migrated)
        sees += f" Old-format coverage: {missing} never came over, shown as not migrated."
    return ClaimRow(
        claim_number=row["claim_number"],
        policy_number=policy_number,
        loss_date=loss_date,
        coverage_generation=view.generation,
        lines_not_migrated=not_migrated,
        document_id=document.document_id if document and status == HAS_DOCUMENTS else None,
        status=status,
        adjuster_sees=sees,
    )
