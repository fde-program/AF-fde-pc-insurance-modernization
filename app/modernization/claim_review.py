"""A person approves each write the claim agent proposes (Week 3, Day 13).

Flow: ``ClaimDesk.ask`` runs the agent. When the model asks for ``change_claim_status`` the
run pauses before the tool, its place is saved in a SQLite checkpointer (so it survives a
restart or deploy) and one ``agent_drafts`` row is written per paused call. An adjuster then
calls ``ClaimDesk.review``:

1. The draft must still be waiting, and the reviewer must be an adjuster (``transition_claim``).
2. A rejection needs a reason.
3. The paused run must still be in the checkpointer; if not, it fails loudly and nothing changes.
4. The decision is written to ``agent_drafts`` first, then the run resumes. The write tool
   itself checks that this approval is on record before it changes the claim. If the process
   stops in between, the same reviewer repeating the same decision finishes it.
5. Any further change the model proposes after a decision is saved as a new draft, under the
   same requester and request.

The request id comes from the server once per request, never from the model, so a repeated
resume or a retried request moves the claim once. The checkpointer holds the conversation, so
how long it is kept is a client decision; drafts are never deleted.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from app.db import connect, transaction
from app.domain import Permission, can
from app.modernization.claim_agent import WRITE_TOOL, Asker, build_agent
from app.repositories import Repositories
from app.services.common import record_audit, utc_now


class ReviewError(ValueError):
    """The review can't go ahead; nothing was changed."""


def checkpoint_path_for(database_path: Path) -> Path:
    """Where paused runs live. The CLI and the approvals page must use the same file."""
    return database_path.parent / "agent-checkpoints.db"


def sqlite_checkpointer(path: Path) -> SqliteSaver:
    path.parent.mkdir(parents=True, exist_ok=True)
    saver = SqliteSaver(sqlite3.connect(path, check_same_thread=False))
    saver.setup()
    return saver


def paused_interrupt_ids(checkpoint_path: Path, thread_id: str) -> set[str]:
    """Interrupts still waiting in a run, read from the checkpoint file (no model needed)."""
    if not checkpoint_path.exists():
        return set()
    saved = sqlite_checkpointer(checkpoint_path).get_tuple(
        {"configurable": {"thread_id": thread_id}}
    )
    if saved is None:
        return set()
    ids: set[str] = set()
    for _task, channel, value in saved.pending_writes or []:
        if channel == "__interrupt__":
            for item in value if isinstance(value, (list, tuple)) else [value]:
                if getattr(item, "id", None):
                    ids.add(item.id)
    return ids


@dataclass
class ClaimDesk:
    database_path: Path
    checkpoint_path: Path
    model: Any = None

    def __post_init__(self) -> None:
        self.repositories = Repositories(self.database_path)
        self.agent = build_agent(
            self.database_path,
            model=self.model,
            checkpointer=sqlite_checkpointer(self.checkpoint_path),
        )

    def ask(self, *, actor_id: str, question: str, request_id: str, thread_id: str):
        """Run one request. Returns the v2 result; any paused write is saved as a draft."""
        config = {"configurable": {"thread_id": thread_id}}
        result = self.agent.invoke(
            {"messages": [{"role": "user", "content": question}]},
            config,
            context=Asker(actor_id=actor_id, request_id=request_id),
            version="v2",
        )
        for waiting in result.interrupts:
            self._save_draft(waiting, thread_id, request_id, actor_id)
        return result

    def _save_draft(self, waiting, thread_id: str, request_id: str, requester_id: str) -> None:
        action = waiting.value  # per-call mode: one tool call per interrupt
        if action.get("name") != WRITE_TOOL:
            return
        with transaction(self.database_path) as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO agent_drafts(
                    claim_number, thread_id, interrupt_id, request_id, requester_id,
                    proposed_json, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'waiting', ?)
                """,
                (
                    action["args"]["claim_number"],
                    thread_id,
                    waiting.id,
                    request_id,
                    requester_id,
                    json.dumps(action["args"], sort_keys=True),
                    utc_now(),
                ),
            )

    def drafts(self, status: str = "waiting") -> list[dict[str, Any]]:
        with connect(self.database_path) as connection:
            rows = connection.execute(
                "SELECT * FROM agent_drafts WHERE status = ? ORDER BY id", (status,)
            ).fetchall()
        return [dict(row) for row in rows]

    def review(self, *, draft_id: int, reviewer_id: str, decision: str, reason: str = ""):
        if decision not in ("approve", "reject"):
            raise ReviewError("Choose approve or reject.")
        reason = (reason or "").strip()
        if decision == "reject" and not reason:
            raise ReviewError("A rejection needs a reason.")
        reviewer = self.repositories.get_actor(reviewer_id)
        if reviewer is None or not can(reviewer.role, Permission.TRANSITION_CLAIM):
            raise ReviewError("Only an adjuster may decide a status change.")
        draft = self._draft(draft_id)
        config = {"configurable": {"thread_id": draft["thread_id"]}}
        paused = draft["interrupt_id"] in {i.id for i in self.agent.get_state(config).interrupts}
        status = "approved" if decision == "approve" else "rejected"

        if draft["status"] != "waiting":
            # Already decided. If the run is still paused, the process stopped between
            # recording the decision and running it: finish the recorded decision (the
            # request id keeps the write to one). A different decision is never applied.
            if paused and draft["status"] == status and draft["reviewer_id"] == reviewer.id:
                return self._resume(draft, config)
            raise ReviewError(f"Draft {draft_id} was already decided.")
        if not paused:
            raise ReviewError(f"No paused run for draft {draft_id}. Nothing was changed.")

        now = utc_now()
        with transaction(self.database_path) as connection:  # record first, then resume
            updated = connection.execute(
                "UPDATE agent_drafts SET status = ?, reviewer_id = ?, reason = ?, decided_at = ?"
                " WHERE id = ? AND status = 'waiting'",
                (status, reviewer.id, reason or None, now, draft_id),
            ).rowcount
            if updated != 1:
                raise ReviewError(f"Draft {draft_id} was already decided.")
            record_audit(
                connection,
                actor_id=reviewer.id,
                action=f"agent_draft.{status}",
                entity_type="claim",
                entity_id=draft["claim_number"],
                details={"draft_id": draft_id, "reason": reason or None},
                created_at=now,
            )
        return self._resume(self._draft(draft_id), config)

    def _resume(self, draft: dict[str, Any], config: dict[str, Any]):
        """Run the recorded decision, then save any new proposal the model makes as a draft."""
        answer = (
            {"type": "approve"}
            if draft["status"] == "approved"
            else {"type": "reject", "message": draft["reason"]}
        )
        result = self.agent.invoke(
            Command(resume={draft["interrupt_id"]: answer}),
            config,
            context=Asker(
                actor_id=draft["reviewer_id"],
                requester_id=draft["requester_id"],
                request_id=draft["request_id"],
            ),
            version="v2",
        )
        for waiting in result.interrupts:
            self._save_draft(
                waiting, draft["thread_id"], draft["request_id"], draft["requester_id"]
            )
        return result

    def _draft(self, draft_id: int) -> dict[str, Any]:
        with connect(self.database_path) as connection:
            row = connection.execute(
                "SELECT * FROM agent_drafts WHERE id = ?", (draft_id,)
            ).fetchone()
        if row is None:
            raise ReviewError(f"No draft {draft_id}.")
        return dict(row)
