"""One token cap for the whole claim, shared by both assistants and the worry step (T33's rule,
Codex's final review of #94). Fake models only; no test makes a network call."""

from __future__ import annotations

import threading

from app.storm_pipeline.assistant_loop import (
    CLAIM_OVER_BUDGET,
    CLAIM_TOKEN_CAP,
    ClaimBudget,
    ToolCall,
    ToolSpec,
    Turn,
    run_assistant,
)
from app.storm_pipeline.assistants_graph import page_findings, run_claim
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import report
from tests.test_storm_assistants_graph import PoliteModel, deps


class HeavyModel(PoliteModel):
    """PoliteModel's moves, but every call reports 15,000 tokens (T33's example)."""

    def __init__(self):
        super().__init__()
        self.calls = 0
        self._lock = threading.Lock()

    def turn(self, system, messages, tools):
        with self._lock:
            self.calls += 1
        t = super().turn(system, messages, tools)
        return Turn(t.calls, 14_000, 1_000, t.text)


def _look_forever_tools():
    return [
        ToolSpec("look", "Look.", {"type": "object", "properties": {}}, lambda: "seen"),
        ToolSpec("finish", "End.", {"type": "object", "properties": {}}, lambda: {}, final=True),
    ]


class Looker:
    name = "fake"

    def __init__(self, tokens):
        self.tokens = tokens
        self.calls = 0

    def turn(self, system, messages, tools):
        self.calls += 1
        return Turn([ToolCall(str(self.calls), "look", {})], self.tokens, 0)


def test_the_first_call_goes_and_the_second_is_stopped_when_it_would_pass_the_cap():
    budget = ClaimBudget(cap=20_000)
    model = Looker(15_000)
    run = run_assistant(model, "s", "o", _look_forever_tools(), claim_budget=budget)
    # 2,000 estimated before the first call: it goes. Then 15,000 + 15,000 would pass 20,000.
    assert model.calls == 1
    assert run.stop == CLAIM_OVER_BUDGET
    assert budget.used == 15_000 and budget.held == 0 and budget.over


def test_spend_from_one_assistant_counts_against_the_other():
    budget = ClaimBudget(cap=40_000)
    first = Looker(15_000)
    run_assistant(first, "s", "o", _look_forever_tools(), claim_budget=budget)
    second = Looker(15_000)
    run = run_assistant(second, "s", "o", _look_forever_tools(), claim_budget=budget)
    assert first.calls == 2  # 2,000 then 15,000 + 15,000 = 30,000 fit; a third would pass
    assert second.calls == 0  # 30,000 spent + 15,000 would pass 40,000: no call at all
    assert run.stop == CLAIM_OVER_BUDGET


def test_a_failed_call_gives_its_reservation_back():
    from app.storm_pipeline.assistant_loop import AssistantModelError

    class Broken:
        name = "fake"

        def turn(self, *_):
            raise AssistantModelError("down")

    budget = ClaimBudget(cap=20_000)
    run_assistant(Broken(), "s", "o", _look_forever_tools(), claim_budget=budget)
    assert budget.held == 0 and budget.used == 0 and not budget.over


def test_in_the_graph_both_assistants_share_one_cap_and_the_claim_needs_a_person(
    addon_db, tmp_path
):
    model = HeavyModel()
    d = deps(addon_db, tmp_path, model)
    d.claim_token_cap = 20_000
    state = run_claim(d, "RB-7909")
    # Each assistant may make its first call on the 2,000 estimate; after that nothing fits.
    assert model.calls <= 2
    calls = Store(d.store_path).calls("RB-7909")
    assert len(calls) == model.calls
    rows = page_findings(state)
    over = [r for r in rows if r["id"] == "needs-person:over-budget:RB-7909"]
    assert over and "Over the limit, needs a person" in over[0]["text"]
    assert "20,000" in over[0]["text"]
    page = report.claim_view("RB-7909", db=tmp_path / "storm.db")
    assert any("Over the limit, needs a person" in f["text"] for f in page["findings"])
    assert state["steps_ran"][-1] == "adjuster_page"  # the file still reaches the adjuster


def test_the_worry_step_counts_against_the_same_cap(addon_db, tmp_path):
    model = PoliteModel()
    d = deps(addon_db, tmp_path, model)
    run_claim(d, "RB-7909")
    budget = d.budgets["RB-7909"]
    steps = Store(d.store_path).calls("RB-7909")
    assert budget.used == sum(c["tokens_in"] + c["tokens_out"] for c in steps)
    assert budget.used > 0 and budget.held == 0


def test_under_the_cap_no_over_the_limit_line(addon_db, tmp_path):
    state = run_claim(deps(addon_db, tmp_path, PoliteModel()), "RB-7909")
    assert not any(r["id"].startswith("needs-person:") for r in page_findings(state))


def test_each_run_starts_the_count_again(addon_db, tmp_path):
    d = deps(addon_db, tmp_path, PoliteModel())
    run_claim(d, "RB-7909")
    first = d.budgets["RB-7909"]
    run_claim(d, "RB-7909")
    assert d.budgets["RB-7909"] is not first


def test_the_cap_is_above_both_assistants_and_the_worry_step_together():
    from app.storm_pipeline.assistant_loop import TOKEN_BUDGET
    from app.storm_pipeline.review_assistant import WORRY_TOKEN_BUDGET

    assert CLAIM_TOKEN_CAP == 2 * TOKEN_BUDGET + WORRY_TOKEN_BUDGET
