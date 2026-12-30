"""Graph state, reducers and the envelopes for each handoff (to the model, to the report).

Rules: no name, address, contact detail, narrative, paper body, reply text, original path or
photo bytes ever go in here. Keys more than one node writes have a reducer; keys written by
one node only say which node in a comment (tests/test_storm_graph.py checks it).
"""

from __future__ import annotations

import operator
from typing import Annotated, Literal, TypedDict

from app.storm_pipeline.tools import job_runner

JobInput = job_runner.JobInput


def by_id(old: list[dict] | None, new: list[dict] | None) -> list[dict]:
    """Merge by "id": a rerun of a step replaces its own items instead of adding copies."""
    merged = {item["id"]: item for item in old or []}
    merged.update({item["id"]: item for item in new or []})
    return list(merged.values())


class PaperFacts(TypedDict):
    document_id: str
    kind: str  # estimate, invoice, receipt, contractor_report, customer_message, adjuster_note
    dated: str | None
    arrives_on: str | None
    number: str | None
    issued_by: str | None
    total_cents: int | None
    lines_cents: list[int]
    corrected_date: str | None
    instruction_like: bool  # set by our code at load; the body itself is never in the state
    safety_risk: bool  # T31, customer text only: a risk to people (fixed words), set at load
    asks: int  # T31, customer text only: how many times it says it has asked (0 if it doesn't)


class PhotoRef(TypedDict):
    photo_id: str
    masked_sha256: str  # "" when the photo has no listed masked copy
    taken_iso: str | None
    original_sha256: str  # for the same-file check only; never sent anywhere
    same_file_on: list[str]  # "RB-7809 STORM-09-P20": the same original on another claim


class PastClaim(TypedDict):  # number, date, cause and group only: no status word, reason or amount
    claim_number: str
    incident_date: str
    cause: str
    group: str  # location group (parts.py); "other" = not compared
    open: bool


class WorkFact(TypedDict):
    work_id: str
    done_on: str
    batch_id: str


class NeedsPerson(TypedDict):
    id: str
    text: str


class StormReview(JobInput, total=False):
    steps_ran: Annotated[list[str], operator.add]  # every node appends its name
    submission_id: str  # load only
    claim_number: str | None  # load only
    decided: bool  # load only
    note: str  # load or hold_check (never both in one run: decided ends the run)
    storm_date: str  # load only, "2026-10-29"
    reported_part: str  # reported_part only: fixed label from parts.py
    location_group: str  # reported_part only
    part_phrase: str  # reported_part only: "west wall siding"
    report_words: list[str]  # load only: matched words, "two-story", "brick"
    report_safety: bool  # load only (T31): the report's text names a risk to people
    report_asks: int  # load only (T31): times the report's text says it has asked
    policy_started: str | None  # load only
    papers: list[PaperFacts]  # load only
    money_elsewhere: list[dict]  # load only (T31): number, firm and ids on other claims
    photos: list[PhotoRef]  # load only
    past_claims: list[PastClaim]  # load only
    work: list[WorkFact]  # load only
    unmasked: Annotated[list[str], operator.add]  # photo ids held back by the gate
    held: bool  # hold_check only
    evidence_version: str  # load only
    photo_looks: Annotated[list[dict], by_id]  # PhotoLookResult, id = photo_id
    over_cap: list[str]  # photo_facts only: photos past the per-run cap, for a person
    findings: Annotated[list[dict], by_id]  # Finding, stable ids
    missing: list[str]  # complete only
    drafts: list[dict]  # request_draft only
    tokens_used: Annotated[int, operator.add]  # this job's model tokens (in + out)
    model_calls: Annotated[int, operator.add]
    needs_person: Annotated[list[NeedsPerson], by_id]
    loss_date: str  # load only (T38): from the report's dtIncident, never created_at
    received_on: str | None  # load only (T38): from intake.jsonl
    policy_document: dict  # load only (T38): {"document_id" or None, "on": loss date}
    coverage: list[dict]  # load only (T38): via coverage_view on the claim's frozen snapshot
    sends: list[dict]  # send_request only (T37): what happened to each request this job


# ---- Envelopes -------------------------------------------------------------------------------


class PhotoLookRequest(TypedDict):  # what crosses to the model (only part label + bytes go in)
    photo_id: str  # for our bookkeeping; not put in the prompt text
    masked_sha256: str  # must match agent_inputs.json
    reported_part: str  # fixed label
    tier: Literal["cheap"]  # a second look on a stronger model is backlog
    tokens_left: int  # checked before the call
    same_bytes: list[str]  # other photo ids on this claim with identical masked bytes


class PhotoLookTask(TypedDict):  # what a Send carries to one photo_look branch
    request: PhotoLookRequest
    claim: str
    job_id: int


View = Literal[
    "shows_reported_damage",
    "shows_part_no_damage",
    "shows_other_damage",
    "nothing_useful",
    "too_dark_or_blurred",
    "unclear",
    "not_looked_at",
]


class PhotoLookResult(TypedDict):  # what comes back, validated against fixed labels
    id: str  # photo_id: two photos with identical bytes each keep their own result
    photo_id: str
    masked_sha256: str  # the cache key only ("" when the photo has no masked copy)
    view: View
    long_standing_signs: Literal["yes", "no", "unclear"]
    stories: Literal["one", "two_or_more", "unclear"]
    wall: Literal["siding", "brick", "other", "unclear"]
    tier: Literal["cheap", "strong", "none"]  # strong: the second look settled it
    tokens_in: int | None
    tokens_out: int | None
    why_not: str  # "" or a fixed reason: model off, over budget, reply discarded, timed out
    cached: bool  # True when it came from the store: no call, no spend this job


class Finding(TypedDict):  # what crosses to report.py
    id: str  # check name + source id, same on every run
    kind: Literal["evidence", "fraud_flag", "policy_note"]
    step: str  # node name, used to route a "return" job
    text: str  # facts only
    source: str  # photo id, document id, work id or notice id
    evidence_version: str


class RequestView(TypedDict):  # the only thing the customer-facing draft step can read
    submission_id: str
    missing: list[str]


# T35 (due 5 Jan) seam: the adjuster's question and the agent's answer. Not built this round.
class QuestionRequest(TypedDict):
    claim: str
    finding_id: str
    question: str
    asker: str  # from the sign-in, never typed


class QuestionAnswer(TypedDict):
    text: str
    sources: list[str]
    tools_called: list[str]
