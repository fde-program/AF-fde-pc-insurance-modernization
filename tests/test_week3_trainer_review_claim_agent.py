"""Charles's review of the Week 3 PR (24 Dec): the proposed reason is stored as the claim's event
note, so it may hold no contact details or the claim's private fields; and the reviewer who
resumes the run must be able to see the claim, not only hold the right role. Scripted model,
no network."""

from __future__ import annotations

import pytest
from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from app.db import connect
from app.modernization import claim_agent
from app.modernization.claim_agent import (
    PRIVATE_REASON,
    Asker,
    NotAllowed,
    reason_has_private_details,
)
from app.modernization.claim_review import ClaimDesk
from app.repositories import Repositories
from app.seed import seed_database

CLAIM = "JVM-CL-260016"  # SUBMITTED, so it may move to UNDER_REVIEW
GOOD = {"claim_number": CLAIM, "target_status": "UNDER_REVIEW", "reason": "Intake is complete."}


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def model(*turns):
    return ScriptedModel(messages=iter(turns))


def propose(reason):
    args = {**GOOD, "reason": reason}
    return AIMessage(
        content="", tool_calls=[{"name": "change_claim_status", "args": args, "id": "w1"}]
    )


@pytest.fixture
def paths(tmp_path):
    db = tmp_path / "desk.db"
    seed_database(db)
    return db, tmp_path / "checkpoints.db"


def claim(paths):
    return Repositories(paths[0]).get_claim(CLAIM)


def ask(d, actor="maya.chen"):
    return d.ask(
        actor_id=actor,
        question=f"Please move {CLAIM} into review.",
        request_id="req-1",
        thread_id=f"{actor}:2026-12-24",
    )


def status_changes(paths):
    with connect(paths[0]) as c:
        return c.execute(
            "SELECT ce.* FROM claim_events ce JOIN claims cl ON cl.id = ce.claim_id"
            " WHERE cl.claim_number = ? AND event_type = 'STATUS_CHANGED'",
            (CLAIM,),
        ).fetchall()


def private_reasons(paths):
    c = claim(paths)
    first_name = c["holder_name"].split()[0]
    return [
        "Customer asked us to call 313-555-0199 back today.",
        "Customer email is jo at example dot com, all forms in.",
        "Intake done, see AS400-123456 in the old system.",
        f"Spoke to {first_name} and intake is complete.",
        f"Spoke to {first_name.lower()} and intake is complete.",
        f"Inspected {c['property_address']} and intake is complete.",
    ]


def test_a_reason_with_private_details_is_refused_before_anyone_is_asked(paths):
    for reason in private_reasons(paths):
        d = ClaimDesk(paths[0], paths[1], model=model(propose(reason), AIMessage(content="ok")))
        result = ask(d)
        assert result.interrupts == (), reason
        assert d.drafts() == [], reason
        tool_msgs = [m for m in result.value["messages"] if isinstance(m, ToolMessage)]
        assert tool_msgs[-1].content == PRIVATE_REASON
        assert claim(paths)["status"] == "SUBMITTED"


def test_a_plain_factual_reason_still_goes_to_a_reviewer(paths):
    d = ClaimDesk(paths[0], paths[1], model=model(propose("Intake is complete.")))
    result = ask(d)
    assert len(result.interrupts) == 1
    assert len(d.drafts()) == 1


def test_the_tool_itself_refuses_a_private_reason_even_without_the_guard(paths):
    """Rechecked on the arguments that really run, not only in the middleware."""
    reader = claim_agent.ClaimReader(Repositories(paths[0]))
    agent = create_agent(
        model(propose("Call them on 313-555-0199."), AIMessage(content="ok")),
        tools=claim_agent.build_tools(reader),
        context_schema=Asker,
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "move it"}]},
        context=Asker(actor_id="eli.brooks", request_id="req-9"),
    )
    tool_msg = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_msg.content == PRIVATE_REASON
    assert status_changes(paths) == []


def test_the_check_leaves_ordinary_claim_facts_alone(paths):
    c = claim(paths)
    for reason in [
        "Two verified evidence records are on file.",
        "Photos arrived on 2026-12-23 and the estimate is in.",
        "Loss date and coverage snapshot checked; intake is complete.",
    ]:
        assert not reason_has_private_details(reason, c), reason


def test_a_reviewer_who_cannot_see_the_claim_changes_nothing(paths, monkeypatch):
    turns = (propose("Intake is complete."), AIMessage(content="Not changed."))
    d = ClaimDesk(paths[0], paths[1], model=model(*turns))
    ask(d)
    (draft,) = d.drafts()

    real = claim_agent.ClaimReader._claim_for

    def reviewer_blocked(self, actor_id, claim_number):
        if actor_id == "eli.brooks":
            raise NotAllowed()
        return real(self, actor_id, claim_number)

    monkeypatch.setattr(claim_agent.ClaimReader, "_claim_for", reviewer_blocked)
    # The guard turns the refusal into the usual "not allowed" result; nothing may change.
    d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    assert claim(paths)["status"] == "SUBMITTED"
    assert status_changes(paths) == []
