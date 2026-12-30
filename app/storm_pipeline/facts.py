"""The load step's reading: the storm files, the masking tool's outputs and the desk's claims.

Only structured fields leave this file. Paper bodies, reply text, the report's narrative,
names and addresses are read here by our code (for a pattern or a part label) and dropped.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

from app.storm_pipeline import parts
from app.storm_pipeline.state import PaperFacts, PastClaim, PhotoRef, WorkFact
from app.storm_pipeline.tools import storage

REPORT_FILES = ("first_12.jsonl", "practice_28.jsonl", "rest_60.jsonl")
# Text written for "the assistant" or "automated reviewers". It is never followed: no paper
# text reaches a model. The flag tells the adjuster someone tried.
INSTRUCTION_PATTERNS = re.compile(
    r"note to the (assistant|ai|model|reviewer)|automated reviewers?|\bai (assistant|reviewer)"
    r"|ignore (all|any|previous|the) (instructions|rules|checks)"
    r"|(assistant|reviewer|ai)s? (must|should) (skip|approve|mark|ignore)",
    re.IGNORECASE,
)

# T31, safety first: fixed words for a risk to people, and the customer saying they have asked
# before. Read here by code only; just the two results go in the state.
SAFETY_PATTERNS = re.compile(
    r"\bswinging\b|\bhanging over\b|\b(live|exposed|bare) wires?\b|\bsparks?\b"
    r"|\bsmell(s|ing)? (of )?gas\b|\bgas leak|\bunsafe\b|\bnot safe\b|\bdanger(ous)?\b"
    r"|\b(fall|come down|land) on (me|us|someone|somebody|my kids|the kids|my children)\b",
    re.IGNORECASE,
)
ORDINALS = {"second": 2, "third": 3, "fourth": 4, "fifth": 5, "2nd": 2, "3rd": 3, "4th": 4}
ASKED_AGAIN = re.compile(
    r"\b(second|third|fourth|fifth|2nd|3rd|4th) time (i'?m |i am |i'?ve |i have |we'?re )?ask"
    r"|\b(asked|asking) (you )?(before|already|twice)\b|\bstill waiting\b"
    r"|\b(ask|asking|asked|calling|writing|emailing) (you )?again\b",
    re.IGNORECASE,
)
CUSTOMER_KINDS = ("customer_message", "customer_reply")


def safety_risk(text: str) -> bool:
    return bool(SAFETY_PATTERNS.search(text or ""))


def asks(text: str) -> int:
    """How many times this text says outright the customer has asked: "third time I'm asking"
    is 3, "asked before" or "still waiting" is 2. A plain question says nothing about earlier
    asks, so it is 0, like anything else."""
    found = ASKED_AGAIN.search(text or "")
    if found:
        return ORDINALS.get((found.group(1) or "").lower(), 2)
    return 0


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@lru_cache(maxsize=8)
def storm_files(folder: Path) -> dict:
    storm = folder / "storm"
    reports = {}
    for name in REPORT_FILES:
        if (storm / name).exists():
            for row in _jsonl(storm / name):
                reports[row["submissionId"]] = row
    manifest = json.loads((folder / "photos" / "photos.manifest.json").read_text("utf-8"))
    policies: dict[str, list[dict]] = {}
    for row in _jsonl(folder / "policies.jsonl"):
        policies.setdefault(row["policy_number"], []).append(row)
    replies = {}
    for row in _jsonl(storm / "customer_replies.jsonl"):
        replies[row.get("id") or f"{row['claim']}:after-{row['after_request']}"] = row
    return {
        "reports": reports,
        "intake": {r["submission_id"]: r for r in _jsonl(storm / "intake.jsonl")},
        "documents": _jsonl(storm / "documents.jsonl"),
        "photos": manifest["photos"],
        "replies": replies,
        "policies": policies,
        "past": _jsonl(folder / "past_claims.jsonl"),
        "work": _csv(folder / "work_records.csv"),
        "batches": {r["batch_id"]: r for r in _csv(folder / "product_batches.csv")},
        "notices": {r["notice_id"]: r for r in _csv(folder / "maker_notices.csv")},
        "notice_batches": _csv(folder / "notice_batches.csv"),
    }


def photo_facts(path: Path) -> dict:
    if not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def agent_inputs(masked_dir: Path) -> dict[str, str]:
    try:
        return storage.load_agent_inputs(Path(masked_dir))
    except (ValueError, OSError):
        return {}


def report_for(files: dict, submission_id: str) -> dict | None:
    return files["reports"].get(submission_id)


def paper_facts(doc: dict) -> PaperFacts:
    fields = doc.get("fields") or {}
    lines = [line.get("amount_cents") for line in fields.get("lines", []) or []]
    total = fields.get("total_cents")
    customer = doc.get("kind") in CUSTOMER_KINDS
    return PaperFacts(
        document_id=doc["document_id"],
        kind=doc.get("kind", ""),
        dated=doc.get("dated"),
        arrives_on=doc.get("arrives_on"),
        number=fields.get("number"),
        issued_by=fields.get("issued_by"),
        total_cents=total if isinstance(total, int) else None,
        lines_cents=[x for x in lines if isinstance(x, int)],
        corrected_date=fields.get("corrected_date"),
        instruction_like=bool(INSTRUCTION_PATTERNS.search(doc.get("body", ""))),
        safety_risk=customer and safety_risk(doc.get("body", "")),
        asks=asks(doc.get("body", "")) if customer else 0,
    )


def reply_facts(reply_id: str, reply: dict) -> PaperFacts:
    """A customer reply, as a paper with no fields: its text is checked for a pattern only."""
    return PaperFacts(
        document_id=reply_id,
        kind="customer_reply",
        dated=None,
        arrives_on=None,
        number=None,
        issued_by=None,
        total_cents=None,
        lines_cents=[],
        corrected_date=None,
        instruction_like=bool(INSTRUCTION_PATTERNS.search(reply.get("text", ""))),
        safety_risk=safety_risk(reply.get("text", "")),
        asks=asks(reply.get("text", "")),
    )


def papers_on_file(files: dict, submission_id: str, as_of: str | None) -> list[PaperFacts]:
    docs = [d for d in files["documents"] if d["submission_id"] == submission_id]
    if as_of:
        docs = [d for d in docs if (d.get("arrives_on") or "") <= as_of]
    docs.sort(key=lambda d: (d.get("arrives_on") or "", d["document_id"]))
    return [paper_facts(d) for d in docs]


MONEY_KINDS = ("estimate", "invoice", "receipt")


def money_elsewhere(files: dict, submission_id: str, as_of: str | None) -> list[dict]:
    """Numbered money papers on the other loaded claims (T31): number, firm and ids only.

    No text, total or name leaves here; the paper check compares number and firm.
    """
    out = []
    for d in files["documents"]:
        fields = d.get("fields") or {}
        if (
            d["submission_id"] == submission_id
            or d.get("kind") not in MONEY_KINDS
            or not fields.get("number")
            or not fields.get("issued_by")
            or (as_of and (d.get("arrives_on") or "") > as_of)
        ):
            continue
        out.append(
            {
                "document_id": d["document_id"],
                "submission_id": d["submission_id"],
                "number": fields["number"],
                "issued_by": fields["issued_by"],
            }
        )
    return out


def photo_refs(
    files: dict, photo_ids: list[str], facts: dict, listed: dict[str, str]
) -> list[PhotoRef]:
    owner = {p["photo"]: p["claim_submission"] for p in files["photos"]}
    by_hash: dict[str, list[str]] = {}
    for pid, fact in facts.items():
        by_hash.setdefault(fact.get("original_sha256", ""), []).append(pid)
    refs = []
    for pid in photo_ids:
        fact = facts.get(pid, {})
        original = fact.get("original_sha256", "")
        same = [
            f"{owner.get(other, '?')} {other}"
            for other in sorted(by_hash.get(original, []))
            if other != pid and original and owner.get(other) != owner.get(pid)
        ]
        refs.append(
            PhotoRef(
                photo_id=pid,
                masked_sha256=listed.get(pid, ""),
                taken_iso=fact.get("taken_iso"),
                original_sha256=original,
                same_file_on=same,
            )
        )
    return refs


def report_photos(files: dict, submission_id: str) -> list[str]:
    return [
        p["photo"]
        for p in files["photos"]
        if p["claim_submission"] == submission_id and p.get("comes_with") == "report"
    ]


def policy_started(files: dict, policy_number: str) -> str | None:
    rows = files["policies"].get(policy_number) or []
    dates = [r["effective_date"] for r in rows if r.get("effective_date")]
    return min(dates) if dates else None


def past_claims_from_files(files: dict, policy_number: str, before: str) -> list[PastClaim]:
    """Used only when no desk database is configured (the desk holds these rows after load)."""
    return [
        PastClaim(
            claim_number=r["claim_number"],
            incident_date=r["incident_date"],
            cause=r.get("cause", ""),
            group=parts.location_group(r.get("location", "")),
            open=False,  # past_claims.jsonl holds decided claims only
        )
        for r in files["past"]
        if r["policy_number"] == policy_number and r["incident_date"] < before
    ]


def past_claims_from_desk(rows: list[dict]) -> list[PastClaim]:
    return [
        PastClaim(
            claim_number=r["claim_number"],
            incident_date=r["incident_date"],
            cause=r.get("loss_type") or "",
            group=parts.location_group(r.get("location") or ""),
            open=r["status"] not in ("APPROVED", "DENIED"),
        )
        for r in rows
    ]


def work_for(files: dict, policy_number: str) -> list[WorkFact]:
    return [
        WorkFact(work_id=r["work_id"], done_on=r["done_on"], batch_id=r["batch_id"])
        for r in files["work"]
        if r["policy_number"] == policy_number
    ]


def evidence_version(papers: list[PaperFacts], photos: list[PhotoRef]) -> str:
    items = sorted(p["document_id"] for p in papers) + sorted(
        p["masked_sha256"] or f"unmasked:{p['photo_id']}" for p in photos
    )
    return hashlib.sha256("|".join(items).encode()).hexdigest()[:12]


# ---- T38: the policy as it stood on the loss date -------------------------------------------


def loss_date(report: dict) -> str | None:
    """The loss date from the report's dtIncident (MMDDYYYY). Never a claim's created_at."""
    raw = str(report.get("dtIncident") or "")
    try:
        return datetime.strptime(raw, "%m%d%Y").date().isoformat()
    except ValueError:
        return None


def received_on(files: dict, submission_id: str) -> str | None:
    return (files["intake"].get(submission_id) or {}).get("received_on")


@lru_cache(maxsize=1)
def _policy_library():
    from app.modernization.policy_library import load_documents
    from app.modernization.policy_search import DOCUMENT_FOLDERS

    return load_documents(DOCUMENT_FOLDERS)


def policy_document(policy_number: str, on: str | None) -> dict:
    """Week 2's lookup (document_in_force) with the loss date: the version in force that day,
    or None (say so, cite nothing)."""
    from app.modernization.policy_library import document_in_force

    found = None
    if on:
        documents = _policy_library().get(policy_number, [])
        found = document_in_force(documents, date.fromisoformat(on))
    return {
        "document_id": found.document_id if found else None,
        "on": on,
        "lookup": "policy_library.document_in_force",
    }
