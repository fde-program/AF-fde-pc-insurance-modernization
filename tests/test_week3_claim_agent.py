"""Week 3 claim agent on two read tools: scripted model, no network."""

from __future__ import annotations

import json
import sqlite3

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from app.modernization import claim_agent
from app.modernization.claim_agent import NOT_ALLOWED, UNAVAILABLE, Asker, build_agent
from app.seed import seed_database

PERSONAL = ("AS400", "holder", "address", "summary", "reason", "body", "location")


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self  # the script decides the calls


def scripted(*calls, answer="Done."):
    turns = [
        AIMessage(content="", tool_calls=[{"name": n, "args": a, "id": f"c{i}"}])
        for i, (n, a) in enumerate(calls)
    ]
    return ScriptedModel(messages=iter([*turns, AIMessage(content=answer)]))


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "agent.db"
    seed_database(path)
    return path


def run(db, model, actor="eli.brooks", question="Where does JVM-CL-260014 stand?"):
    agent = build_agent(db, model=model)
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question}]}, context=Asker(actor_id=actor)
    )
    return [m for m in result["messages"] if isinstance(m, ToolMessage)]


def test_adjuster_reads_status_then_evidence(db):
    tools = run(
        db,
        scripted(
            ("get_claim_status", {"claim_number": "JVM-CL-260014"}),
            ("list_claim_evidence", {"claim_number": "JVM-CL-260014"}),
        ),
    )
    status = json.loads(tools[0].content)
    evidence = json.loads(tools[1].content)
    assert status["claim_number"] == "JVM-CL-260014"
    assert status["coverage"]["readable"] is True
    assert {"evidence_number", "category", "status", "checksum_on_file"} <= set(evidence[0])


def test_unmigrated_dwelling_limit_is_never_zero(db):
    (msg,) = run(db, scripted(("get_claim_status", {"claim_number": "JVM-CL-250902"})))
    coverage = json.loads(msg.content)["coverage"]
    dwelling = next(x for x in coverage["limits"] if x["line"] == "Dwelling")
    assert dwelling == {"line": "Dwelling", "amount_usd": None, "migrated": False}
    assert coverage["say_exactly"].startswith(
        "The dwelling limit never came over from the old system, so it can't be shown."
    )


def test_tool_results_hold_nothing_personal(db):
    tools = run(
        db,
        scripted(
            ("get_claim_status", {"claim_number": "JVM-CL-250902"}),
            ("list_claim_evidence", {"claim_number": "JVM-CL-250902"}),
        ),
    )
    text = " ".join(m.content for m in tools)
    for word in PERSONAL:
        assert word not in text
    assert "000000" not in text


def test_model_cannot_ask_as_someone_else(db, monkeypatch):
    """A role without claim access is refused even if the model claims another actor."""
    reads = []
    real = claim_agent.Repositories.get_claim
    monkeypatch.setattr(
        claim_agent.Repositories,
        "get_claim",
        lambda self, n: reads.append(n) or real(self, n),
    )
    tools = run(
        db,
        scripted(("get_claim_status", {"claim_number": "JVM-CL-260014", "actor_id": "eli.brooks"})),
        actor="fnol.bridge",  # system account: denied by default
    )
    assert reads == []
    assert tools[0].status == "error"
    assert tools[0].content == NOT_ALLOWED


def test_unknown_actor_and_unknown_claim_get_the_same_refusal(db):
    (unknown_actor,) = run(
        db, scripted(("get_claim_status", {"claim_number": "JVM-CL-260014"})), actor="nobody"
    )
    (unknown_claim,) = run(db, scripted(("get_claim_status", {"claim_number": "JVM-CL-999999"})))
    assert unknown_actor.content == unknown_claim.content == NOT_ALLOWED


def test_bad_claim_number_never_reaches_the_reader(db, monkeypatch):
    reads = []
    monkeypatch.setattr(claim_agent.ClaimReader, "claim_status", lambda *a: reads.append(a) or {})
    (msg,) = run(db, scripted(("get_claim_status", {"claim_number": "260014"})))
    assert reads == []
    assert msg.status == "error"


def test_database_down_is_an_honest_result(db, monkeypatch):
    def down(self, n):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(claim_agent.Repositories, "get_claim", down)
    (msg,) = run(db, scripted(("get_claim_status", {"claim_number": "JVM-CL-260014"})))
    assert msg.status == "error"
    assert msg.content == UNAVAILABLE


def test_a_bug_is_not_turned_into_a_polite_message(db, monkeypatch):
    def broken(self, n):
        raise KeyError("typo")

    monkeypatch.setattr(claim_agent.Repositories, "get_claim", broken)
    with pytest.raises(KeyError):
        run(db, scripted(("get_claim_status", {"claim_number": "JVM-CL-260014"})))


def test_agent_has_two_reads_and_one_gated_write(db):
    tools = claim_agent.build_tools(claim_agent.ClaimReader(claim_agent.Repositories(db)))
    assert sorted(t.name for t in tools) == [
        "change_claim_status",
        "get_claim_status",
        "list_claim_evidence",
    ]


CLIENT_SENTENCE = "The dwelling limit never came over from the old system, so it can't be shown."


def final_reply(db, model, claim="JVM-CL-250902"):
    agent = build_agent(db, model=model)
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Where does {claim} stand?"}]},
        context=Asker(actor_id="eli.brooks"),
    )
    return result["messages"][-1].content


def test_paraphrased_coverage_gets_the_clients_exact_sentence(db):
    reply = final_reply(
        db,
        scripted(
            ("get_claim_status", {"claim_number": "JVM-CL-250902"}),
            answer="It is DENIED. The limits are not migrated, so they cannot be shown.",
        ),
    )
    assert reply.startswith("It is DENIED.")
    assert CLIENT_SENTENCE in reply


def test_exact_sentence_is_not_added_twice(db):
    note = (
        CLIENT_SENTENCE + " The deductible never came over from the old system, so it can't be"
        " shown."
    )
    reply = final_reply(
        db,
        scripted(("get_claim_status", {"claim_number": "JVM-CL-250902"}), answer=note),
    )
    assert reply.count(CLIENT_SENTENCE) == 1


def test_migrated_claim_reply_is_left_alone(db):
    reply = final_reply(
        db,
        scripted(("get_claim_status", {"claim_number": "JVM-CL-260014"}), answer="Under review."),
        claim="JVM-CL-260014",
    )
    assert reply == "Under review."
