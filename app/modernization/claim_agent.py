"""Claim desk agent: two read tools and one approved write (Week 3, Days 11 to 13).

An adjuster asks about a claim in plain words; the model picks which read tool to call next,
our code runs it, and the result goes back until the model can answer. The agent only reads:
it has no tool that changes a claim, records a decision or moves money.

Rules the code enforces, not the prompt:

- Who is asking comes from the server's sign-in as runtime context (``Asker``). It is never a
  tool argument, so the model can't ask "as" someone else.
- Deny by default: an unknown actor, a system account or a role without ``view_claim`` is
  refused before any claim is read. Unknown claims get the same refusal text, so nobody can
  probe which claim numbers exist.
- Tool arguments are schema-checked (full claim number, ``JVM-CL-`` plus six digits).
- Coverage is read only through ``coverage_view``. A generation-1 limit of 0 is "not migrated",
  never $0, and comes with the client's exact sentence.
- Nothing personal reaches the model: no policyholder name, address, claim narrative,
  evidence body text, decision reason or AS400 case reference.
- Expected failures (refusal, database unavailable, a business rule saying no) come back to
  the model as error results; anything else is a bug and stops the run.
- The one write, ``change_claim_status``, pauses for a person (``HumanInTheLoopMiddleware``,
  per call). It runs only when an adjuster's approval is already recorded in
  ``agent_drafts`` for this request, and a server-issued request id makes it run once. It can
  never approve, deny or pay a claim. Review and resume live in ``claim_review``.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware, after_agent, wrap_tool_call
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import AIMessage, ToolMessage
from opentelemetry import trace
from pydantic import BaseModel, Field, ValidationError

from app.db import connect
from app.domain import ClaimStatus, DomainError, Permission, can
from app.legacy.coverage import UnknownCoverageShape, coverage_view
from app.modernization.evidence_prompt import AS400_REF, required_coverage_note
from app.modernization.llm_client import DEFAULT_MODEL
from app.modernization.policy_search import GATEWAY_ENV
from app.repositories import Repositories
from app.services.claims import ClaimService
from app.services.next_step_audit import CONTACT_IN_NOTE, _as_checked

LOG = logging.getLogger("loss_desk.agent")
# One span per tool call. Attributes are ids and the tool name only, never a policyholder detail,
# a reason or a claim's contents. With no OpenTelemetry SDK set up, these spans cost nothing.
TRACER = trace.get_tracer("loss_desk.claim_agent")

CLAIM_NUMBER_PATTERN = r"^JVM-CL-\d{6}$"
NOT_ALLOWED = (
    "You don't have access to this claim, or it doesn't exist. "
    "If you think you should, ask your claims supervisor."
)
UNAVAILABLE = (
    "The claims system didn't answer. Tell the adjuster it is unavailable right now, "
    "and don't guess what the claim says."
)
SYSTEM_PROMPT = (
    "You help Juniper Vale claims staff see where a claim stands: its status, its frozen "
    "coverage and its evidence. Use the tools; never guess a value they didn't return. "
    "If a tool says a value is not migrated or missing, say so in those words. State facts "
    "only: never recommend or predict an outcome, and never say a claim should be approved, "
    "denied or paid. A person decides. You may propose a status change with "
    "change_claim_status; an adjuster approves or rejects it. If it is rejected, tell the "
    "person the reason and don't propose it again."
)
WRITE_TOOL = "change_claim_status"
BAD_PROPOSAL = (
    "That status change isn't one you can propose. Only UNDER_REVIEW, EVIDENCE_REQUIRED or "
    "READY_DECISION, with a full claim number and a one-sentence reason."
)
NOT_APPROVED = "This change has no recorded approval from an adjuster, so nothing was changed."
PRIVATE_REASON = (
    "That reason can't be used. Take out any phone number, email, name, address or old case "
    "reference, then propose the change again with only the facts about the claim."
)


def reason_has_private_details(reason: str, claim: dict[str, Any]) -> bool:
    """The reason is stored as the claim's event note, so it must hold no contact details, no
    legacy case reference and none of this claim's policyholder fields (Charles, PR review)."""
    text = _as_checked(reason)
    if CONTACT_IN_NOTE.search(text) or AS400_REF.search(text):
        return True
    lowered = text.lower()
    for field in ("holder_name", "property_address", "location"):
        value = str(claim.get(field) or "").strip().lower()
        if len(value) >= 3 and value in lowered:
            return True
    # Any name part, in any case, as a whole word: a stored note must not name the policyholder.
    for part in str(claim.get("holder_name") or "").split():
        if len(part) >= 3 and re.search(rf"\b{re.escape(part)}\b", text, re.IGNORECASE):
            return True
    return False


class NotAllowed(Exception):
    """The asker may not read this claim, or it doesn't exist (same answer for both)."""


@dataclass(frozen=True)
class Asker:
    """Set by the server from the sign-in. The model never sees or sets it.

    ``actor_id`` is whoever makes this call: the person asking, or the reviewer on resume.
    ``requester_id`` carries the person who asked onto the resume call. ``request_id`` is
    issued by the server once per request and keys the write so it runs once.
    """

    actor_id: str
    requester_id: str = ""
    request_id: str = ""

    @property
    def asker(self) -> str:
        return self.requester_id or self.actor_id


class StatusChange(BaseModel):
    claim_number: str = Field(pattern=CLAIM_NUMBER_PATTERN, description="Like JVM-CL-260014")
    target_status: Literal["UNDER_REVIEW", "EVIDENCE_REQUIRED", "READY_DECISION"] = Field(
        description="The status to move to. Decisions are not available here."
    )
    reason: str = Field(
        min_length=8, max_length=300, description="One factual sentence: why this move now"
    )


class ClaimLookup(BaseModel):
    claim_number: str = Field(
        pattern=CLAIM_NUMBER_PATTERN,
        description="Full claim number, like JVM-CL-260014",
    )


@dataclass
class ClaimReader:
    """The two reads the agent may do, with the access check in front of both."""

    repositories: Repositories

    def _claim_for(self, actor_id: str, claim_number: str) -> dict[str, Any]:
        actor = self.repositories.get_actor(actor_id)
        if actor is None or self._is_system(actor_id):
            raise NotAllowed()
        if not can(actor.role, Permission.VIEW_CLAIM):
            raise NotAllowed()
        claim = self.repositories.get_claim(claim_number)
        if claim is None:
            raise NotAllowed()
        return claim

    def _is_system(self, actor_id: str) -> bool:
        system_ids = {a.id for a in self.repositories.list_actors(kind="system")}
        return actor_id in system_ids

    def claim_status(self, actor_id: str, claim_number: str) -> dict[str, Any]:
        claim = self._claim_for(actor_id, claim_number)
        snapshot = claim["coverage_snapshot"]
        return {
            "claim_number": claim["claim_number"],
            "status": claim["status"],
            "loss_type": claim["loss_type"],
            "incident_date": claim["incident_date"],
            "decided_at": claim.get("decided_at"),
            "verified_evidence_count": claim["verified_count"],
            "coverage": _coverage_for_model(snapshot),
        }

    def claim_evidence(self, actor_id: str, claim_number: str) -> list[dict[str, Any]]:
        claim = self._claim_for(actor_id, claim_number)
        return [
            {
                "evidence_number": item["evidence_number"],
                "category": item["category"],
                "status": item["status"],
                "received_at": item["created_at"],
                "verified_at": item.get("verified_at"),
                # Backfilled legacy records carry an empty checksum; say so, don't hide it.
                "checksum_on_file": bool(item.get("sha256")),
            }
            for item in sorted(claim["evidence"], key=lambda e: e["evidence_number"])
        ]


def _coverage_for_model(snapshot: dict[str, Any]) -> dict[str, Any]:
    try:
        view = coverage_view(snapshot)
    except (UnknownCoverageShape, ValueError, TypeError):
        return {"readable": False, "note": "The frozen coverage could not be read."}

    def line(item) -> dict[str, Any]:
        if item.amount_usd is None:
            return {"line": item.label, "amount_usd": None, "migrated": False}
        return {"line": item.label, "amount_usd": item.amount_usd, "migrated": True}

    result: dict[str, Any] = {
        "readable": True,
        "limits": [line(item) for item in view.lines],
        "deductibles": [line(item) for item in view.deductibles],
    }
    note = required_coverage_note(snapshot)
    if note:
        result["say_exactly"] = note
    return result


def build_tools(reader: ClaimReader) -> list:
    repositories = reader.repositories

    @tool(args_schema=ClaimLookup)
    def get_claim_status(claim_number: str, runtime: ToolRuntime[Asker]) -> dict:
        """Where one claim stands: status, loss type, incident date, decision date, how many
        evidence records are verified, and the coverage limits and deductibles frozen when the
        claim was opened. Use this first for any question about a claim's status or coverage."""
        return reader.claim_status(runtime.context.asker, claim_number)

    @tool(args_schema=ClaimLookup)
    def list_claim_evidence(claim_number: str, runtime: ToolRuntime[Asker]) -> list:
        """Each evidence record on one claim: its number, category, status (RECEIVED, VERIFIED
        or REJECTED), when it arrived and was verified, and whether a checksum is on file. Use
        this when asked what evidence is in, missing, verified or rejected."""
        return reader.claim_evidence(runtime.context.asker, claim_number)

    @tool(args_schema=StatusChange)
    def change_claim_status(
        claim_number: str, target_status: str, reason: str, runtime: ToolRuntime[Asker]
    ) -> str:
        """Propose moving one claim to UNDER_REVIEW, EVIDENCE_REQUIRED or READY_DECISION, with
        a one-sentence factual reason. Nothing changes until an adjuster approves it. Use only
        when the person asks for a status change; it can't approve, deny or pay a claim."""
        ctx = runtime.context
        # Rechecked here on the arguments that really run, not only in the middleware.
        claim = reader._claim_for(ctx.asker, claim_number)
        if reason_has_private_details(reason, claim):
            return PRIVATE_REASON
        reviewer = repositories.get_actor(ctx.actor_id)
        if reviewer is None or not can(reviewer.role, Permission.TRANSITION_CLAIM):
            raise NotAllowed()
        # The reviewer must be able to see this claim too, not only hold the right role.
        reader._claim_for(reviewer.id, claim_number)
        if not _approval_recorded(repositories, ctx, reviewer.id, claim_number, target_status):
            return NOT_APPROVED
        return ClaimService(repositories).transition(
            actor=reviewer,
            claim_number=claim_number,
            target=ClaimStatus(target_status),
            note=f"{reason.strip()} (proposed via claim agent for {ctx.asker})",
            idempotency_key=f"{ctx.request_id}:{claim_number}:{target_status}",
        )

    return [get_claim_status, list_claim_evidence, change_claim_status]


def _approval_recorded(
    repositories, ctx: Asker, reviewer_id: str, claim_number: str, target_status: str
) -> bool:
    """An adjuster approved exactly this change: same request, claim, asker, reviewer and the
    same target status. A different target run under the same request id is not approved."""
    if not ctx.request_id:
        return False
    with connect(repositories.database_path) as connection:
        row = connection.execute(
            "SELECT 1 FROM agent_drafts WHERE request_id = ? AND claim_number = ? "
            "AND requester_id = ? AND reviewer_id = ? AND status = 'approved' "
            "AND json_extract(proposed_json, '$.target_status') = ?",
            (ctx.request_id, claim_number, ctx.asker, reviewer_id, target_status),
        ).fetchone()
    return row is not None


# Refusal wording -> the kind recorded on the span. Fixed words only, never what was sent.
REFUSAL_KINDS = {
    NOT_ALLOWED: "not_allowed",
    UNAVAILABLE: "unavailable",
    BAD_PROPOSAL: "bad_proposal",
    PRIVATE_REASON: "private_reason",
    NOT_APPROVED: "not_approved",
}


def make_guard(reader: ClaimReader):
    @wrap_tool_call
    def claim_guard(request, handler):
        """Refusals, an unavailable database and business-rule refusals become results; any
        other error is a bug. Listed before the approval pause, so a person is never asked
        to approve a change on a claim the asker can't see. No side effects before handler."""
        call = request.tool_call
        ctx = request.runtime.context
        claim_number = str(call["args"].get("claim_number") or "")
        with TRACER.start_as_current_span(
            "claim_agent.tool_call",
            attributes={
                "tool.name": call["name"],
                "actor.id": ctx.actor_id,
                "asker.id": ctx.asker,
                "request.id": ctx.request_id or "",
                # Only a well-formed claim number; anything else the model sent is not kept.
                "claim.number": claim_number
                if re.fullmatch(CLAIM_NUMBER_PATTERN, claim_number)
                else "not a claim number",
            },
            # The approval pause leaves this call by raising; that is not an error.
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            try:
                message = _guarded(request, handler, call)
            except BaseException:
                span.set_attribute("tool.outcome", "paused_or_failed")
                raise
            content = getattr(message, "content", None)
            refusal = REFUSAL_KINDS.get(content) if isinstance(content, str) else None
            if refusal or getattr(message, "status", "success") == "error":
                refusal = refusal or "business_rule"
                span.set_attribute("tool.outcome", "refused")
                span.add_event("agent_refused", {"refusal": refusal})
            else:
                span.set_attribute("tool.outcome", "ok")
            return message

    def _guarded(request, handler, call):
        try:
            if call["name"] == WRITE_TOOL:
                try:  # a malformed proposal never reaches a reviewer
                    StatusChange.model_validate(call["args"])
                except ValidationError:
                    return ToolMessage(
                        content=BAD_PROPOSAL, tool_call_id=call["id"], status="error"
                    )
                claim = reader._claim_for(
                    request.runtime.context.asker, call["args"].get("claim_number")
                )
                if reason_has_private_details(call["args"].get("reason", ""), claim):
                    # Refused before the pause, so a reviewer never reads it.
                    return ToolMessage(
                        content=PRIVATE_REASON, tool_call_id=call["id"], status="error"
                    )
            return handler(request)
        except DomainError as err:  # fixed business-rule wording, safe to show
            return ToolMessage(content=str(err), tool_call_id=call["id"], status="error")
        except NotAllowed:
            # Ids only: never a policyholder detail or the claim's contents.
            LOG.warning(
                "agent_refused actor=%s tool=%s claim=%s",
                request.runtime.context.actor_id,
                call["name"],
                call["args"].get("claim_number"),
            )
            return ToolMessage(content=NOT_ALLOWED, tool_call_id=call["id"], status="error")
        except sqlite3.OperationalError:
            LOG.warning("agent_unavailable tool=%s", call["name"])
            return ToolMessage(content=UNAVAILABLE, tool_call_id=call["id"], status="error")

    return claim_guard


def _describe(tool_call, state, runtime) -> str:
    """What the reviewer reads: words, not JSON."""
    a = tool_call["args"]
    return (
        f"Move {a.get('claim_number')} to {a.get('target_status')}. Reason given: {a.get('reason')}"
    )


def _text(message: AIMessage) -> str:
    """The reply's plain text, without any reasoning blocks the model sent."""
    if isinstance(message.content, str):
        return message.content.strip()
    parts = [b.get("text", "") for b in message.content if isinstance(b, dict)]
    return "".join(p for p in parts if p).strip()


@after_agent
def exact_coverage_wording(state, runtime):
    """The client's sentence for a limit that never came over is code's job, not the model's.

    If a tool returned ``say_exactly`` and the final reply doesn't hold that exact text, the
    reply is replaced by its own text plus the sentence, so no paraphrase is the last word.
    """
    notes = []
    for message in state["messages"]:
        if isinstance(message, ToolMessage) and message.status != "error":
            try:
                data = json.loads(message.content)
            except (TypeError, ValueError):
                continue
            note = data.get("coverage", {}).get("say_exactly") if isinstance(data, dict) else None
            if note and note not in notes:
                notes.append(note)
    final = state["messages"][-1]
    if not notes or not isinstance(final, AIMessage) or final.tool_calls:
        return None
    text = _text(final)
    missing = [n for n in notes if n not in text]
    if not missing:
        return None
    fixed = "\n\n".join([text, *missing]) if text else "\n\n".join(missing)
    return {"messages": [AIMessage(content=fixed, id=final.id)]}


def build_model():
    """The real model, Bedrock through the FDE gateway key in .env. Tests pass a fake."""
    from langchain_aws import ChatBedrockConverse

    gateway = os.getenv(GATEWAY_ENV, "").rstrip("/")
    return ChatBedrockConverse(
        model=os.getenv("BEDROCK_MODEL_ID", DEFAULT_MODEL),
        region_name=os.getenv("AWS_REGION", "us-east-1"),
        # The FDE gateway (Dec 15) serves Bedrock under /bedrock; without it, Bedrock direct.
        endpoint_url=f"{gateway}/bedrock" if gateway else None,
        temperature=0,
        max_tokens=600,
    )


def build_agent(database_path: Path, model=None, checkpointer=None):
    reader = ClaimReader(Repositories(database_path))
    return create_agent(
        model=model or build_model(),
        tools=build_tools(reader),
        system_prompt=SYSTEM_PROMPT,
        middleware=[
            make_guard(reader),  # first: refuse before anyone is asked to approve
            HumanInTheLoopMiddleware(
                interrupt_on={
                    WRITE_TOOL: {
                        # Edit is a client question (who may change a proposal); not offered.
                        "allowed_decisions": ["approve", "reject"],
                        "description": _describe,
                    }
                },
                interrupt_mode="per_call",
            ),
            exact_coverage_wording,
        ],
        context_schema=Asker,
        checkpointer=checkpointer,
    )
