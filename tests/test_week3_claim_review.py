"""Week 3 Day 13: a person approves each write, the pause survives a restart, one write per
request. Scripted model, no network."""

from __future__ import annotations

import pytest
from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from app.db import connect
from app.domain import ClaimStatus
from app.modernization import claim_agent
from app.modernization.claim_agent import NOT_APPROVED, Asker
from app.modernization.claim_review import ClaimDesk, ReviewError
from app.repositories import Repositories
from app.seed import seed_database
from app.services.claims import ClaimService

CLAIM = "JVM-CL-260016"  # SUBMITTED, so it may move to UNDER_REVIEW
MOVE = {"claim_number": CLAIM, "target_status": "UNDER_REVIEW", "reason": "Intake is complete."}


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def model(*turns):
    return ScriptedModel(messages=iter(turns))


def propose(args=MOVE):
    return AIMessage(
        content="", tool_calls=[{"name": "change_claim_status", "args": args, "id": "w1"}]
    )


@pytest.fixture
def paths(tmp_path):
    db = tmp_path / "desk.db"
    seed_database(db)
    return db, tmp_path / "checkpoints.db"


def desk(paths, *turns):
    db, checkpoints = paths
    return ClaimDesk(db, checkpoints, model=model(*turns))


def ask(d, actor="maya.chen", request_id="req-1"):
    return d.ask(
        actor_id=actor,
        question=f"Please move {CLAIM} into review.",
        request_id=request_id,
        thread_id=f"{actor}:2026-12-21",
    )


def status(paths, claim=CLAIM):
    return Repositories(paths[0]).get_claim(claim)["status"]


def events(paths):
    with connect(paths[0]) as c:
        return c.execute(
            "SELECT ce.* FROM claim_events ce JOIN claims cl ON cl.id = ce.claim_id"
            " WHERE cl.claim_number = ? AND event_type = 'STATUS_CHANGED'",
            (CLAIM,),
        ).fetchall()


def test_the_run_pauses_before_the_write_and_saves_a_draft(paths):
    d = desk(paths, propose())
    result = ask(d)
    assert len(result.interrupts) == 1
    assert "Move JVM-CL-260016 to UNDER_REVIEW" in result.interrupts[0].value["description"]
    (draft,) = d.drafts()
    assert draft["requester_id"] == "maya.chen" and draft["status"] == "waiting"
    assert status(paths) == "SUBMITTED"


def test_adjuster_approves_then_the_claim_moves_once(paths):
    d = desk(paths, propose(), AIMessage(content="Moved to review."))
    ask(d)
    (draft,) = d.drafts()
    d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert status(paths) == "UNDER_REVIEW"
    (event,) = events(paths)
    assert event["actor_id"] == "eli.brooks"
    (decided,) = d.drafts("approved")
    assert decided["reviewer_id"] == "eli.brooks"
    with pytest.raises(ReviewError, match="already decided"):
        d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert len(events(paths)) == 1


def test_rejection_needs_a_reason_and_the_model_hears_it(paths):
    d = desk(paths, propose(), AIMessage(content="The adjuster said no: photos missing."))
    ask(d)
    (draft,) = d.drafts()
    with pytest.raises(ReviewError, match="reason"):
        d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="reject")
    assert d.drafts()[0]["status"] == "waiting"
    result = d.review(
        draft_id=draft["id"], reviewer_id="eli.brooks", decision="reject", reason="Photos missing"
    )
    tool_msgs = [m for m in result.value["messages"] if isinstance(m, ToolMessage)]
    assert "Photos missing" in tool_msgs[-1].content
    assert status(paths) == "SUBMITTED"
    assert d.drafts("rejected")[0]["reason"] == "Photos missing"


@pytest.mark.parametrize("reviewer", ["priya.nair", "maya.chen", "fnol.bridge", "nobody"])
def test_only_an_adjuster_decides(paths, reviewer):
    d = desk(paths, propose())
    ask(d)
    (draft,) = d.drafts()
    with pytest.raises(ReviewError, match="adjuster"):
        d.review(draft_id=draft["id"], reviewer_id=reviewer, decision="approve")
    assert status(paths) == "SUBMITTED"


def test_the_pause_survives_a_restart(paths):
    ask(desk(paths, propose()))  # this process "ends" here
    restarted = desk(paths, AIMessage(content="Moved to review."))
    (draft,) = restarted.drafts()
    restarted.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert status(paths) == "UNDER_REVIEW"


def test_resume_with_no_paused_run_fails_loudly(paths, tmp_path):
    ask(desk(paths, propose()))
    lost = ClaimDesk(paths[0], tmp_path / "other-checkpoints.db", model=model())
    (draft,) = lost.drafts()
    with pytest.raises(ReviewError, match="No paused run"):
        lost.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert status(paths) == "SUBMITTED"
    assert lost.drafts()[0]["status"] == "waiting"


def test_refused_before_anyone_is_asked(paths):
    d = desk(paths, propose(), AIMessage(content="No access."))
    result = ask(d, actor="fnol.bridge")
    assert result.interrupts == ()
    assert d.drafts() == []


@pytest.mark.parametrize("target", ["APPROVED", "DENIED"])
def test_decisions_are_never_proposed(paths, target):
    d = desk(paths, propose({**MOVE, "target_status": target}), AIMessage(content="Can't."))
    result = ask(d)
    assert result.interrupts == ()
    assert d.drafts() == []
    assert status(paths) == "SUBMITTED"


def test_write_without_a_recorded_approval_changes_nothing(paths):
    """Even if the pause were taken out, the tool won't write without a recorded approval."""
    reader = claim_agent.ClaimReader(Repositories(paths[0]))
    agent = create_agent(
        model(propose(), AIMessage(content="ok")),
        tools=claim_agent.build_tools(reader),
        middleware=[claim_agent.make_guard(reader)],
        context_schema=Asker,
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "move it"}]},
        context=Asker(actor_id="eli.brooks", request_id="req-9"),
    )
    tool_msg = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_msg.content == NOT_APPROVED
    assert status(paths) == "SUBMITTED"


def test_same_request_id_moves_the_claim_once(paths):
    service = ClaimService(Repositories(paths[0]))
    actor = Repositories(paths[0]).get_actor("eli.brooks")
    args = dict(
        actor=actor,
        claim_number=CLAIM,
        target=ClaimStatus.UNDER_REVIEW,
        note="Intake is complete.",
        idempotency_key="req-1:JVM-CL-260016:UNDER_REVIEW",
    )
    first = service.transition(**args)
    again = service.transition(**args)  # a retry after a dropped connection
    assert first == again == "JVM-CL-260016 moved from SUBMITTED to UNDER_REVIEW."
    assert len(events(paths)) == 1


def test_an_approval_interrupted_before_it_runs_can_be_finished(paths, monkeypatch):
    """Codex P1: the process stops after the approval is recorded but before the write."""
    d = desk(paths, propose(), AIMessage(content="Moved to review."))
    ask(d)
    (draft,) = d.drafts()
    real_invoke = d.agent.invoke

    def crash(*args, **kwargs):
        raise RuntimeError("process stopped")

    monkeypatch.setattr(d.agent, "invoke", crash)
    with pytest.raises(RuntimeError):
        d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert status(paths) == "SUBMITTED"
    monkeypatch.setattr(d.agent, "invoke", real_invoke)
    with pytest.raises(ReviewError, match="already decided"):  # a different decision: no
        d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="reject", reason="x y")
    with pytest.raises(ReviewError, match="adjuster"):  # someone else: no
        d.review(draft_id=draft["id"], reviewer_id="theo.martin", decision="approve")
    d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert status(paths) == "UNDER_REVIEW"
    assert len(events(paths)) == 1
    with pytest.raises(ReviewError, match="already decided"):  # finished: nothing left to run
        d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")


def test_a_second_proposal_after_a_decision_becomes_a_draft(paths):
    """Codex P1: an interrupt returned by review is saved, under the same requester."""
    second = {**MOVE, "claim_number": "JVM-CL-260014", "target_status": "READY_DECISION"}
    d = desk(
        paths,
        propose(),
        AIMessage(
            content="", tool_calls=[{"name": "change_claim_status", "args": second, "id": "w2"}]
        ),
    )
    ask(d)
    (first,) = d.drafts()
    result = d.review(draft_id=first["id"], reviewer_id="eli.brooks", decision="approve")
    assert len(result.interrupts) == 1
    (nxt,) = d.drafts()
    assert nxt["claim_number"] == "JVM-CL-260014"
    assert nxt["requester_id"] == "maya.chen" and nxt["request_id"] == first["request_id"]
