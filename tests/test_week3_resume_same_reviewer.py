"""Codex question: a second adjuster can't finish another adjuster's interrupted approval."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from app.db import connect
from app.modernization.claim_review import ReviewError
from tests.test_week3_claim_review import ask, desk, events, paths, propose, status  # noqa: F401


def test_only_the_recorded_reviewer_can_finish_an_interrupted_approval(paths, monkeypatch):  # noqa: F811
    db, _ = paths
    with connect(db) as connection:
        connection.execute(
            "INSERT INTO actors(id, name, role, title) VALUES "
            "('sam.ortiz', 'Sam Ortiz', 'adjuster', 'Claims adjuster')"
        )
        connection.commit()
    d = desk(paths, propose(), AIMessage(content="Moved to review."))
    ask(d)
    (draft,) = d.drafts()
    real_invoke = d.agent.invoke

    def crash(*args, **kwargs):
        raise RuntimeError("process stopped")

    monkeypatch.setattr(d.agent, "invoke", crash)
    with pytest.raises(RuntimeError):
        d.review(draft_id=draft["id"], reviewer_id="eli.brooks", decision="approve")
    monkeypatch.setattr(d.agent, "invoke", real_invoke)

    with pytest.raises(ReviewError, match="already decided"):
        d.review(draft_id=draft["id"], reviewer_id="sam.ortiz", decision="approve")
    assert status(paths) == "SUBMITTED"
    assert events(paths) == []
