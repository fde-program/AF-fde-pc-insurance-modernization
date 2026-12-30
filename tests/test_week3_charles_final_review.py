"""Charles's review of PR #77 (24 Dec): three comments.

1. The write tool runs only the exact target status the adjuster approved.
2. Each tool call is one OpenTelemetry span, with ids and the tool name only; refusals are events.
3. A real double click (a second or two apart) records one turn-down, not two.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage

from app.db import connect, transaction
from app.modernization import claim_agent
from app.modernization.claim_agent import NOT_APPROVED, Asker
from app.repositories import Repositories
from app.seed import seed_database
from app.services.common import record_audit
from app.services.next_step_audit import ACTION, record_draft_discarded
from tests.test_week3_claim_review import CLAIM, MOVE, model, propose, status


@pytest.fixture
def paths(tmp_path):
    db = tmp_path / "desk.db"
    seed_database(db)
    return db, tmp_path / "checkpoints.db"


def approved_draft(db, target="UNDER_REVIEW", request_id="req-7"):
    """An adjuster (Eli) approved Maya's proposal to move CLAIM to `target`."""
    with transaction(db) as c:
        c.execute(
            "INSERT INTO agent_drafts(claim_number, thread_id, interrupt_id, request_id,"
            " requester_id, proposed_json, status, reviewer_id, decided_at, created_at)"
            " VALUES (?, 't', 'i-1', ?, 'maya.chen', ?, 'approved', 'eli.brooks',"
            " '2026-12-24T10:00:00Z', '2026-12-24T09:59:00Z')",
            (CLAIM, request_id, json.dumps({**MOVE, "target_status": target}, sort_keys=True)),
        )


def run_write(db, args):
    reader = claim_agent.ClaimReader(Repositories(db))
    agent = create_agent(
        model(propose(args), AIMessage(content="Done.")),
        tools=claim_agent.build_tools(reader),
        middleware=[claim_agent.make_guard(reader)],
        context_schema=Asker,
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "move it"}]},
        context=Asker(actor_id="eli.brooks", requester_id="maya.chen", request_id="req-7"),
    )
    return next(m for m in result["messages"] if isinstance(m, ToolMessage))


# ---- 1. only the approved target ----------------------------------------------------------


def test_a_different_target_under_the_same_request_is_not_approved(paths):
    db = paths[0]
    approved_draft(db, target="UNDER_REVIEW")
    tool_msg = run_write(db, {**MOVE, "target_status": "EVIDENCE_REQUIRED"})
    assert tool_msg.content == NOT_APPROVED
    assert status(paths) == "SUBMITTED"


def test_the_approved_target_still_moves_the_claim(paths):
    db = paths[0]
    approved_draft(db, target="UNDER_REVIEW")
    tool_msg = run_write(db, MOVE)
    assert "moved from SUBMITTED to UNDER_REVIEW" in tool_msg.content
    assert status(paths) == "UNDER_REVIEW"


# ---- 2. one span per tool call ------------------------------------------------------------


class FakeSpan:
    def __init__(self, name, attributes):
        self.name, self.attributes, self.events = name, dict(attributes), []

    def set_attribute(self, key, value):
        self.attributes[key] = value

    def add_event(self, name, attributes=None):
        self.events.append((name, dict(attributes or {})))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeTracer:
    def __init__(self):
        self.spans = []

    def start_as_current_span(self, name, attributes=None, **kwargs):
        span = FakeSpan(name, attributes or {})
        self.spans.append(span)
        return span


ALLOWED_KEYS = {"tool.name", "actor.id", "asker.id", "request.id", "claim.number", "tool.outcome"}


def test_a_refused_write_is_a_span_with_ids_only(paths, monkeypatch):
    tracer = FakeTracer()
    monkeypatch.setattr(claim_agent, "TRACER", tracer)
    run_write(paths[0], MOVE)  # no approval recorded: refused
    (span,) = tracer.spans
    assert span.name == "claim_agent.tool_call"
    assert set(span.attributes) <= ALLOWED_KEYS
    assert span.attributes["tool.name"] == "change_claim_status"
    assert span.attributes["claim.number"] == CLAIM
    assert span.attributes["tool.outcome"] == "refused"
    assert span.events == [("agent_refused", {"refusal": "not_approved"})]
    # Never the reason, or anything else the model wrote.
    assert MOVE["reason"] not in json.dumps(span.attributes)


def test_a_read_is_a_span_too_and_odd_claim_text_is_not_kept(paths, monkeypatch):
    tracer = FakeTracer()
    monkeypatch.setattr(claim_agent, "TRACER", tracer)
    reader = claim_agent.ClaimReader(Repositories(paths[0]))
    odd = "JVM-CL-260016 call Morgan at 313-555-0199"
    read = AIMessage(
        content="",
        tool_calls=[{"name": "get_claim_status", "args": {"claim_number": odd}, "id": "r1"}],
    )
    agent = create_agent(
        model(read, AIMessage(content="ok")),
        tools=claim_agent.build_tools(reader),
        middleware=[claim_agent.make_guard(reader)],
        context_schema=Asker,
    )
    agent.invoke(
        {"messages": [{"role": "user", "content": "status?"}]},
        context=Asker(actor_id="eli.brooks", request_id="req-8"),
    )
    (span,) = tracer.spans
    assert span.attributes["tool.name"] == "get_claim_status"
    assert span.attributes["claim.number"] == "not a claim number"
    assert "313-555-0199" not in json.dumps(span.attributes)


# ---- 3. a real double click counts once ---------------------------------------------------

TURN_DOWN_CLAIM = "JVM-CL-260015"


def _earlier_turn_down(db, seconds_ago):
    at = (datetime.now(UTC) - timedelta(seconds=seconds_ago)).replace(microsecond=0)
    with transaction(db) as c:
        record_audit(
            c,
            actor_id="eli.brooks",
            action=ACTION,
            entity_type="claim",
            entity_id=TURN_DOWN_CLAIM,
            details={"missing_items": [], "reason": "not_needed_yet"},
            created_at=at.isoformat().replace("+00:00", "Z"),
        )


def _turn_downs(db):
    with connect(db) as c:
        return c.execute("SELECT COUNT(*) FROM audit_log WHERE action = ?", (ACTION,)).fetchone()[0]


@pytest.mark.parametrize("seconds_ago", [1, 2, 9])
def test_a_second_click_seconds_later_is_the_same_turn_down(paths, seconds_ago):
    db = paths[0]
    _earlier_turn_down(db, seconds_ago)
    record_draft_discarded(Repositories(db), "eli.brooks", TURN_DOWN_CLAIM, "not_needed_yet")
    assert _turn_downs(db) == 1


def test_a_turn_down_after_the_window_is_a_new_one(paths):
    db = paths[0]
    _earlier_turn_down(db, 11)
    record_draft_discarded(Repositories(db), "eli.brooks", TURN_DOWN_CLAIM, "not_needed_yet")
    assert _turn_downs(db) == 2
