"""Claim desk agent on two read tools (Week 3, Days 11 and 12).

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
- Expected failures (refusal, database unavailable) come back to the model as error results;
  anything else is a bug and stops the run.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import after_agent, wrap_tool_call
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import AIMessage, ToolMessage
from pydantic import BaseModel, Field

from app.domain import Permission, can
from app.legacy.coverage import UnknownCoverageShape, coverage_view
from app.modernization.evidence_prompt import required_coverage_note
from app.modernization.llm_client import DEFAULT_MODEL
from app.modernization.policy_search import GATEWAY_ENV
from app.repositories import Repositories

LOG = logging.getLogger("loss_desk.agent")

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
    "denied or paid. A person decides."
)


class NotAllowed(Exception):
    """The asker may not read this claim, or it doesn't exist (same answer for both)."""


@dataclass(frozen=True)
class Asker:
    """Set by the server from the sign-in. The model never sees or sets it."""

    actor_id: str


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
    except UnknownCoverageShape:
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
    @tool(args_schema=ClaimLookup)
    def get_claim_status(claim_number: str, runtime: ToolRuntime[Asker]) -> dict:
        """Where one claim stands: status, loss type, incident date, decision date, how many
        evidence records are verified, and the coverage limits and deductibles frozen when the
        claim was opened. Use this first for any question about a claim's status or coverage."""
        return reader.claim_status(runtime.context.actor_id, claim_number)

    @tool(args_schema=ClaimLookup)
    def list_claim_evidence(claim_number: str, runtime: ToolRuntime[Asker]) -> list:
        """Each evidence record on one claim: its number, category, status (RECEIVED, VERIFIED
        or REJECTED), when it arrived and was verified, and whether a checksum is on file. Use
        this when asked what evidence is in, missing, verified or rejected."""
        return reader.claim_evidence(runtime.context.actor_id, claim_number)

    return [get_claim_status, list_claim_evidence]


@wrap_tool_call
def claim_guard(request, handler):
    """Refusals and an unavailable database become results; any other error is a bug."""
    call = request.tool_call
    try:
        return handler(request)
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


def build_agent(database_path: Path, model=None):
    reader = ClaimReader(Repositories(database_path))
    return create_agent(
        model=model or build_model(),
        tools=build_tools(reader),
        system_prompt=SYSTEM_PROMPT,
        middleware=[claim_guard, exact_coverage_wording],
        context_schema=Asker,
    )
