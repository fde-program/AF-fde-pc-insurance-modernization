"""Week 3: adjusters approve or reject the claim agent's proposals on /approvals. Offline."""

from __future__ import annotations

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app.db import connect
from app.modernization.claim_review import ClaimDesk, checkpoint_path_for
from tests.conftest import choose_role, csrf_from

CLAIM = "JVM-CL-260016"
MOVE = {"claim_number": CLAIM, "target_status": "UNDER_REVIEW", "reason": "Intake is complete."}


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


@pytest.fixture
def desk(app):
    db = app.state.settings.database_path
    turns = [
        AIMessage(
            content="", tool_calls=[{"name": "change_claim_status", "args": MOVE, "id": "w1"}]
        ),
        AIMessage(content="Done."),
    ]
    d = ClaimDesk(db, checkpoint_path_for(db), model=ScriptedModel(messages=iter(turns)))
    app.state.claim_desk = d
    d.ask(
        actor_id="maya.chen",
        question=f"Please move {CLAIM} into review.",
        request_id="req-1",
        thread_id="maya.chen:2026-12-21",
    )
    return d


def claim_status(app):
    with connect(app.state.settings.database_path) as c:
        row = c.execute("SELECT status FROM claims WHERE claim_number = ?", (CLAIM,)).fetchone()
    return row["status"]


def holder_name(app):
    with connect(app.state.settings.database_path) as c:
        return c.execute(
            "SELECT p.holder_name FROM claims c JOIN policies p ON p.id = c.policy_id"
            " WHERE c.claim_number = ?",
            (CLAIM,),
        ).fetchone()[0]


def test_empty_state(client):
    choose_role(client, "eli.brooks")
    page = client.get("/approvals")
    assert page.status_code == 200
    assert "Nothing is waiting for your approval." in page.text


def test_page_lists_the_waiting_draft_without_holder_details(app, client, desk):
    choose_role(client, "eli.brooks")
    page = client.get("/approvals")
    assert CLAIM in page.text and "Move to Under review" in page.text
    assert "Intake is complete." in page.text and 'href="/approvals"' in page.text
    assert holder_name(app) not in page.text
    assert "AS400" not in page.text


def test_approve_moves_the_claim_once_and_shows_it_decided(app, client, desk):
    choose_role(client, "eli.brooks")
    (draft,) = desk.drafts()
    token = csrf_from(client.get("/approvals"))
    response = client.post(f"/approvals/{draft['id']}", data={"decision": "approve", "csrf": token})
    assert response.status_code == 200 and "moved" in response.text
    assert claim_status(app) == "UNDER_REVIEW"
    again = client.post(f"/approvals/{draft['id']}", data={"decision": "approve", "csrf": token})
    assert "already decided" in again.text
    with connect(app.state.settings.database_path) as c:
        moves = c.execute(
            "SELECT COUNT(*) FROM claim_events ce JOIN claims cl ON cl.id = ce.claim_id"
            " WHERE cl.claim_number = ? AND event_type = 'STATUS_CHANGED'",
            (CLAIM,),
        ).fetchone()[0]
    assert moves == 1
    page = client.get("/approvals")
    assert "Nothing is waiting for your approval." in page.text
    assert "Recently decided" in page.text and "Approved" in page.text


def test_reject_without_a_reason_changes_nothing(app, client, desk):
    choose_role(client, "eli.brooks")
    (draft,) = desk.drafts()
    token = csrf_from(client.get("/approvals"))
    response = client.post(
        f"/approvals/{draft['id']}", data={"decision": "reject", "reason": " ", "csrf": token}
    )
    assert "reason" in response.text
    assert desk.drafts()[0]["status"] == "waiting"
    assert claim_status(app) == "SUBMITTED"


@pytest.mark.parametrize("actor", ["priya.nair", "maya.chen"])
def test_non_adjusters_get_403(client, desk, actor):
    choose_role(client, "eli.brooks")
    token = csrf_from(client.get("/approvals"))
    choose_role(client, actor)
    assert client.get("/approvals").status_code == 403
    (draft,) = desk.drafts()
    response = client.post(f"/approvals/{draft['id']}", data={"decision": "approve", "csrf": token})
    assert response.status_code == 403
    assert desk.drafts()[0]["status"] == "waiting"
    assert 'href="/approvals"' not in client.get("/").text


def test_missing_or_bad_csrf_is_refused(app, client, desk):
    choose_role(client, "eli.brooks")
    (draft,) = desk.drafts()
    missing = client.post(f"/approvals/{draft['id']}", data={"decision": "approve"})
    bad = client.post(f"/approvals/{draft['id']}", data={"decision": "approve", "csrf": "0" * 64})
    assert missing.status_code >= 400 and bad.status_code == 403
    assert desk.drafts()[0]["status"] == "waiting"
    assert claim_status(app) == "SUBMITTED"


def test_an_unavailable_agent_does_not_claim_the_decision_was_saved(app, client, desk):
    choose_role(client, "eli.brooks")
    (draft,) = desk.drafts()
    token = csrf_from(client.get("/approvals"))

    def broken(**_kwargs):
        raise RuntimeError("model unavailable")

    desk.review = broken
    response = client.post(f"/approvals/{draft['id']}", data={"decision": "approve", "csrf": token})
    assert "Nothing was changed" in response.text and "saved" not in response.text
    assert claim_status(app) == "SUBMITTED"


def test_a_saved_approval_whose_run_stopped_can_be_finished(app, client, desk):
    choose_role(client, "eli.brooks")
    (draft,) = desk.drafts()
    token = csrf_from(client.get("/approvals"))
    real_resume = desk._resume

    def stop(*_args, **_kwargs):
        raise RuntimeError("model unavailable")

    desk._resume = stop
    response = client.post(f"/approvals/{draft['id']}", data={"decision": "approve", "csrf": token})
    assert "saved" in response.text and "Finish" in response.text
    assert claim_status(app) == "SUBMITTED"
    desk._resume = real_resume
    finished = client.post(f"/approvals/{draft['id']}", data={"decision": "approve", "csrf": token})
    assert "moved" in finished.text and claim_status(app) == "UNDER_REVIEW"
    assert ">Finish<" not in client.get("/approvals").text
