"""The storm lead's morning list (Frank, 28 Dec): safety first (T31), then held claims (T33).

One entry per claim the runner has seen, in this order:

1. "customer reports a safety risk and has asked more than once", from the safety-first check
   on the claim's latest loaded state (fixed line and claim reference only);
2. a held claim says it is held, who has to lift it (the adjuster who set it), since when, and
   the reason the adjuster gave;
3. everything else, with how many findings wait for the adjuster.

Nothing here decides anything or changes a claim. The same top lines go at the top of each
adjuster page (replay.render_pages).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.storm_pipeline import holds
from app.storm_pipeline.checks import safety_first
from app.storm_pipeline.config import Deps
from app.storm_pipeline.runner import final_state, make_runner
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import report


@dataclass
class Entry:
    claim: str
    safety: bool = False
    hold: dict | None = None
    waiting: int = 0
    top: list[str] = field(default_factory=list)  # the lines for the top of the adjuster's file


def _latest_loaded(deps: Deps) -> dict[str, dict]:
    """Each claim's latest state that got past load (a held claim's too: load runs first)."""
    runner = make_runner(deps)
    try:
        rows = runner.conn.execute("SELECT id, claim FROM storm_jobs ORDER BY id").fetchall()
        latest: dict[str, dict] = {}
        for row in rows:
            state = final_state(runner, row["id"])
            if "papers" in state:
                latest[row["claim"]] = state
            else:
                latest.setdefault(row["claim"], {})
        return latest
    finally:
        runner.close()


def entries(deps: Deps) -> list[Entry]:
    store = Store(deps.store_path)
    waiting = {r["claim"]: r["pending"] or 0 for r in report.claims(deps.report_db)}
    out = []
    for claim, state in _latest_loaded(deps).items():
        entry = Entry(claim, safety_first.flagged(state), store.active_hold(claim))
        entry.waiting = waiting.get(claim, 0)
        if entry.safety:
            entry.top.append(safety_first.LINE)
        if entry.hold:
            entry.top.append(holds.hold_line(entry.hold))
        out.append(entry)
    out.sort(key=lambda e: (not e.safety, e.hold is None, e.claim))
    return out


def lines(deps: Deps) -> list[str]:
    out = []
    for e in entries(deps):
        shown = e.top or [f"{e.waiting} finding(s) wait for the adjuster"]
        out.append(f"{e.claim} " + "; ".join(shown))
    return out


def top_lines(deps: Deps) -> dict[str, list[str]]:
    return {e.claim: e.top for e in entries(deps) if e.top}
