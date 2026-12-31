"""Harold Chen, 30 Dec: every run shows the cost per file, how many files stopped over the
limit, and which claims needed the stronger model."""

from __future__ import annotations

from scripts import storm_assistants as sa


def row(claim, usd, over=False, models=("claude-haiku-5-5",)):
    return {"claim": claim, "usd": usd, "over_cap": over, "models": list(models)}


def test_the_totals_name_the_over_limit_files_and_the_stronger_model():
    rows = [
        row("RB-7901", 0.01),
        row("RB-7902", 0.02, over=True),
        row("RB-7903", 0.03, models=("claude-haiku-5-5", "claude-sonnet-5-6")),
        row("RB-7925", None, models=()),
    ]
    lines = sa.totals(rows)
    assert lines[0] == "Average per file that used a model: $0.0200."
    assert lines[1] == ("Over the limit (150,000 tokens), sent to a person: 1 of 4 (RB-7902).")
    assert lines[2] == "Needed the stronger model: RB-7903 (claude-sonnet-5-6)."


def test_no_over_limit_and_no_stronger_model_say_so():
    lines = sa.totals([row("RB-7901", 0.01)])
    assert lines[1].endswith("0 of 1.") and lines[2].startswith("Needed the stronger model: none")


def test_the_summary_carries_over_cap_and_models():
    state = {
        "claim": "RB-7901",
        "steps_ran": ["file_assistant"],
        "file_result": {"outcome": "ready", "over_cap": 1, "why": "Over the limit."},
    }
    calls = [{"tokens_in": 10, "tokens_out": 2, "model": "claude-haiku-5-5"}]
    s = sa.summary("RB-7901", state, calls)
    assert s["over_cap"] is True and s["models"] == ["claude-haiku-5-5"]


def test_a_cheaper_model_is_not_counted_as_the_stronger_one():
    lines = sa.totals([row("RB-7901", 0.01, models=("amazon.nova-lite-v1:0",))])
    assert lines[2].startswith("Needed the stronger model: none")
