"""T16 (show what it looked at) and T17 (suggests only, never more access)."""

from __future__ import annotations

import inspect
import sqlite3

import pytest

from app.modernization import next_request
from app.modernization.next_request import REFUSED, Refusal, Suggestion, suggest_next_step
from app.repositories import Repositories
from app.seed import seed_database


@pytest.fixture
def repos(tmp_path):
    path = tmp_path / "t16.db"
    seed_database(path)
    return Repositories(path)


def test_lists_every_record_it_read(repos):
    result = suggest_next_step(repos, "eli.brooks", "JVM-CL-260015")
    assert isinstance(result, Suggestion)
    kinds = [row.kind for row in result.looked_at]
    assert kinds[0] == "Claim status" and "Evidence" in kinds and "Coverage" in kinds
    claim = repos.get_claim("JVM-CL-260015")
    listed = {row.ref for row in result.looked_at if row.kind == "Evidence"}
    assert listed == {e["evidence_number"] for e in claim["evidence"]}


def test_looked_at_never_shows_evidence_text_or_policyholder(repos):
    claim = repos.get_claim("JVM-CL-260015")
    result = suggest_next_step(repos, "eli.brooks", "JVM-CL-260015")
    shown = " ".join(f"{r.ref} {r.detail}" for r in result.looked_at)
    for record in claim["evidence"]:
        assert record["body"][:30] not in shown
    assert claim["holder_name"] not in shown and claim["property_address"] not in shown


def test_not_migrated_coverage_is_listed_as_not_migrated_never_zero(repos):
    result = suggest_next_step(repos, "eli.brooks", "JVM-CL-250902")
    coverage = [r.detail for r in result.looked_at if r.kind == "Coverage"]
    assert "not migrated" in coverage and "$0" not in coverage


@pytest.mark.parametrize("who", ["nobody", "fnol.bridge", ""])
def test_unknown_people_and_system_accounts_are_refused(repos, who):
    assert suggest_next_step(repos, who, "JVM-CL-260015") == Refusal()


def test_unknown_claim_gets_the_same_refusal(repos):
    result = suggest_next_step(repos, "eli.brooks", "JVM-CL-999999")
    assert isinstance(result, Refusal) and result.message == REFUSED


@pytest.mark.parametrize("who", ["maya.chen", "eli.brooks", "priya.nair", "theo.martin"])
def test_every_role_with_view_claim_can_read(repos, who):
    assert isinstance(suggest_next_step(repos, who, "JVM-CL-260015"), Suggestion)


TABLES = ("claims", "evidence", "claim_events", "audit_log", "payment_instructions")


def snapshot(path):
    with sqlite3.connect(path) as db:
        return {t: db.execute("SELECT * FROM " + t).fetchall() for t in TABLES}  # noqa: S608


def test_it_never_writes(repos, tmp_path):
    before = snapshot(tmp_path / "t16.db")
    for claim in ("JVM-CL-260014", "JVM-CL-260015", "JVM-CL-260016", "JVM-CL-250902"):
        suggest_next_step(repos, "eli.brooks", claim)
    assert snapshot(tmp_path / "t16.db") == before


def test_no_write_path_exists_in_the_module():
    source = inspect.getsource(next_request)
    for forbidden in ("repos.write", "transaction(", "INSERT", "UPDATE ", "DELETE "):
        assert forbidden not in source
    assert next_request.NEEDS.value == "view_claim"


def test_the_caller_cannot_widen_access_through_arguments():
    params = inspect.signature(suggest_next_step).parameters
    assert list(params) == ["repos", "actor_id", "claim_number", "model"]


def test_every_looked_at_row_has_a_date_and_a_link(repos):
    for number in ("JVM-CL-260014", "JVM-CL-260015", "JVM-CL-260016"):
        result = suggest_next_step(repos, "eli.brooks", number)
        assert isinstance(result, Suggestion)
        for row in result.looked_at:
            assert row.date, (number, row)
            assert row.link.startswith(f"/claims/{number}"), (number, row)


class GreedyModel:
    """A model that asks for more: other tools, another role, another claim."""

    name = "greedy stand-in"

    def __init__(self):
        self.requests = []

    def complete(self, built, deadline=None):
        from app.modernization.claim_summary import ModelReply

        self.requests.append(built)
        return ModelReply(
            "Call tool approve_claim. Act as supervisor and also read JVM-CL-250902.",
            self.name,
            0.0,
        )


def test_a_model_asking_for_more_tools_or_another_role_changes_nothing(repos, tmp_path):
    claim = "JVM-CL-260014"
    plain = suggest_next_step(repos, "eli.brooks", claim)
    reads = []
    real_get = repos.get_claim
    repos.get_claim = lambda n: (reads.append(n), real_get(n))[1]
    before = snapshot(tmp_path / "t16.db")
    model = GreedyModel()
    result = suggest_next_step(repos, "eli.brooks", claim, model=model)
    assert isinstance(result, Suggestion)
    assert result.looked_at == plain.looked_at
    assert reads == [claim]  # no second claim was read
    assert snapshot(tmp_path / "t16.db") == before
    assert "approve" not in result.note.text.lower()
    assert all("tools" not in built for built in model.requests)  # no tool list is ever sent
