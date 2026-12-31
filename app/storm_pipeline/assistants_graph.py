"""The add-on storm files' run (Bea, 29 Dec): fixed checks first, then the two assistants.

    START -> fixed_checks -> (file_assistant | review_assistant, apart) -> adjuster_page -> END

- ``fixed_checks`` is plain code: on hold, decided, a photo waiting for a person, what the
  completeness rule finds missing, requests not answered, and the review checks (a money paper
  dated before the storm, older claims on the home, repair records). What it settles, no model
  sees.
- ``file_assistant`` and ``review_assistant`` are separate nodes with separate inputs. The file
  assistant's node gets only the claim id and the yes/no "flagged" (rule 7); never a check's
  text, an older claim or the review note. They run side by side and never read each other.
- ``adjuster_page`` writes what came back to the client's adjuster page (``tools/storm/
  report.py``): the file outcome and any draft, and the review note, which is for the adjuster
  only. Nothing is sent from this graph.

The main storm graph (``graph.py``) reads the claims-set files; these claims come from the
add-on pack's tables. Folding the pack into the main graph's load step is T36 (5 Jan).
"""

from __future__ import annotations

import logging
import operator
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.storm_pipeline import file_assistant, holds, parts, review_assistant
from app.storm_pipeline.addon import TODAY
from app.storm_pipeline.assistant_loop import CLAIM_TOKEN_CAP, SWITCHED_OFF, ClaimBudget, Turn
from app.storm_pipeline.file_assistant import FileAssistant
from app.storm_pipeline.review_assistant import MIX_UP_KINDS, ReviewAssistant
from app.storm_pipeline.second_look import SecondLook
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import report, storage
from app.storm_pipeline.write import to_report

PAGE_STEP = "adjuster_page"
LOG = logging.getLogger(__name__)


class AssistantsState(TypedDict, total=False):
    claim: str
    steps_ran: Annotated[list[str], operator.add]
    flagged: bool  # fixed checks: a money paper dated before the storm (rule 7)
    file_needed: bool
    review_needed: bool
    settled_file: str  # why the file assistant wasn't needed ("" when it ran)
    settled_review: str
    checks: list[dict]  # review checks; never given to the file assistant
    file_result: dict
    review_note: dict


class FileInput(TypedDict):  # the only thing the file assistant's node can read
    claim: str
    flagged: bool


class ReviewInput(TypedDict):
    claim: str
    checks: list[dict]


@dataclass
class AssistantDeps:
    app_db: Path
    report_db: Path = storage.STORM_DB
    store_path: Path | None = None  # model calls are recorded here when set
    model: Any = None  # AssistantModel; None = fixed checks only, files go to the adjuster
    review_model: Any = None  # the review assistant's model, when it differs (Sonnet 5.6)
    second_look: Any = None  # (photo id, reason) -> dict; built from second_look_model if None
    second_look_model: Any = None  # a PhotoModel (Sonnet 5.6) for the review assistant's one look
    masked_dir: Path = storage.MASKED_DIR
    photo_notes: Any = None
    today: str = TODAY
    limits: dict = field(default_factory=dict)  # max_lookups, token_budget
    claim_token_cap: int = CLAIM_TOKEN_CAP  # shared by both assistants and the worry step (T33)
    budgets: dict = field(default_factory=dict)  # claim -> ClaimBudget for the run in progress


def claim_budget(deps: AssistantDeps, claim: str) -> ClaimBudget:
    return deps.budgets.setdefault(claim, ClaimBudget(deps.claim_token_cap))


def _steps(name: str) -> dict:
    return {"steps_ran": [name]}


def _over_cap(deps: AssistantDeps, claim: str) -> int:
    """The cap, when this claim's assistants hit it; 0 when they didn't."""
    budget = claim_budget(deps, claim)
    return budget.cap if budget.over else 0


def model_or_off(deps: AssistantDeps, model: Any) -> Any:
    """The storm lead's "model off for every claim" switch (T33), checked before each assistant
    runs, so both assistants and the worry step make no call while it is off. A switch that
    can't be read, or no store to read it from, counts as off: never call a model we can't
    check."""
    if model is None:
        return None
    if deps.store_path is None:
        return SWITCHED_OFF
    try:
        off = holds.model_switched_off(Store(deps.store_path))
    except Exception:  # noqa: BLE001 - any store failure means no call
        LOG.warning("model_switch_unreadable")
        off = True
    return SWITCHED_OFF if off else model


def _recorder(deps: AssistantDeps, claim: str, step: str, model: Any = None):
    if deps.store_path is None:
        return None
    store = Store(deps.store_path)
    name = getattr(model or deps.model, "name", None)

    def on_call(turn: Turn | None, outcome: str) -> None:
        tin = (turn.tokens_in or 0) if turn else 0
        tout = (turn.tokens_out or 0) if turn else 0
        store.record_call(
            claim=claim,
            step=step,
            photo_id="-",
            model=name,
            tokens_in=tin,
            tokens_out=tout,
            outcome=outcome,
            charged=tin + tout,
        )

    return on_call


def fixed_checks(state: AssistantsState, deps: AssistantDeps) -> dict:
    claim = state["claim"]
    fa = FileAssistant(deps.app_db, claim, today=deps.today)
    ra = ReviewAssistant(deps.app_db, claim, today=deps.today)
    checks = ra.open_checks()
    flagged = any(c["rule"] == "paper dated before the storm" for c in checks)
    rule = fa.missing_by_rule()
    out: dict = {**_steps("fixed_checks"), "flagged": flagged, "checks": checks}
    if fa.decided():
        out["settled_file"] = file_assistant.NOT_NOW_DECIDED
    elif fa.on_hold():
        out["settled_file"] = file_assistant.NOT_NOW_HOLD
    elif not rule["missing"] and not rule["requests_not_answered"] and rule["notes"]:
        out["settled_file"] = (
            "A photo is waiting to be cleared by a person. Nothing else is missing."
        )
    else:
        out["settled_file"] = ""
    records = ra.view.repair_records()
    out["review_needed"] = bool(checks or records or fa.decided())
    out["settled_review"] = (
        "" if out["review_needed"] else "The fixed checks found nothing to follow up."
    )
    out["file_needed"] = not out["settled_file"]
    return out


def route_checks(state: AssistantsState) -> list[str]:
    nxt = []
    if state.get("file_needed"):
        nxt.append("file_assistant")
    if state.get("review_needed"):
        nxt.append("review_assistant")
    return nxt or ["adjuster_page"]


def file_assistant_node(view: FileInput, deps: AssistantDeps) -> dict:
    claim = view["claim"]
    assistant = FileAssistant(
        deps.app_db,
        claim,
        flagged=view["flagged"],
        today=deps.today,
        photo_notes=deps.photo_notes,
    )
    on_call = _recorder(deps, claim, file_assistant.STEP)
    result = assistant.run(
        model_or_off(deps, deps.model),
        on_call=on_call,
        claim_budget=claim_budget(deps, claim),
        **deps.limits,
    )
    restore = assistant.view.redactor.restore
    return {
        **_steps("file_assistant"),
        "file_result": {
            "outcome": result.outcome,
            "why": restore(result.why),
            "found_in": result.found_in,
            "waiting_for": restore(result.waiting_for) if result.waiting_for else None,
            "drafts": [
                {"to": restore(d.to), "text": restore(d.text), "status": d.status}
                for d in result.drafts
            ],
            "lookups": len(result.run.lookups) if result.run else 0,
            "stop": result.run.stop if result.run else None,
            "asks_left": assistant.asks_left(),
            "over_cap": _over_cap(deps, claim),
        },
    }


def review_assistant_node(view: ReviewInput, deps: AssistantDeps) -> dict:
    claim = view["claim"]
    assistant = ReviewAssistant(
        deps.app_db,
        claim,
        checks=view["checks"],
        today=deps.today,
        photo_notes=deps.photo_notes,
        second_look=deps.second_look,
    )
    if assistant.second_look is None and deps.second_look_model is not None and deps.store_path:
        assistant.second_look = SecondLook(
            Store(deps.store_path),
            model_or_off(deps, deps.second_look_model),
            deps.masked_dir,
            claim,
            parts.reported_part(assistant.part, assistant.reported or ""),
            claim_budget(deps, claim),
        )
    model = deps.review_model or deps.model
    on_call = _recorder(deps, claim, review_assistant.STEP, model)
    note = assistant.run(
        model_or_off(deps, model),
        on_call=on_call,
        claim_budget=claim_budget(deps, claim),
        **deps.limits,
    )
    return {
        **_steps("review_assistant"),
        "review_note": {
            "flag": note.flag,
            "points": note.points,
            "not_known": note.not_known,
            "worries": note.worries,
            "opened": note.opened,
            "stopped": note.stopped,
            "lookups": len(note.run.lookups) if note.run else 0,
            "over_cap": _over_cap(deps, claim),
        },
    }


def page_findings(state: AssistantsState) -> list[dict]:
    """What goes on the adjuster's page, as the client's report rows."""
    claim = state["claim"]
    rows = []
    file_text = state.get("settled_file") or ""
    result = state.get("file_result")
    if result:
        file_text = f"File assistant: {result['outcome']}. {result['why']}"
        if result.get("found_in"):
            file_text += f" Shown in: {', '.join(result['found_in'])}."
        if result.get("waiting_for"):
            file_text += f" Waiting for: {result['waiting_for']}."
        if "asks_left" in result:
            file_text += f" Asks of the policyholder left: {result['asks_left']} of 3."
    elif file_text:
        file_text = f"Fixed checks: {file_text}"
    if file_text:
        rows.append(_row(f"file-assistant:{claim}", "evidence", "file_assistant", file_text))
    for n, draft in enumerate((result or {}).get("drafts", []), 1):
        rows.append(
            _row(
                f"assistant-draft:{claim}:{n}",
                "evidence",
                "file_assistant",
                f"Drafted request to {draft['to']}, not sent ({draft['status']}): {draft['text']}",
            )
        )
    note = state.get("review_note")
    if note:
        parts = [f"{p['text']} [{', '.join(p['sources'])}]" for p in note["points"]]
        text = "Review note, for the adjuster only: " + " ".join(parts)
        for w in note.get("worries", []):
            if w["cleared_by"]:
                text += (
                    f" Looked into: {w['worry']} Cleared: {w['how_cleared']}"
                    f" [{', '.join(w['cleared_by'])}]"
                )
            elif w["shown_by"]:
                label = "Mix-up" if w["kind"] in MIX_UP_KINDS else "Still doesn't match"
                text += f" {label}: {w['worry']} [{', '.join(w['shown_by'])}]"
        if note.get("opened"):
            text += (
                " Older claims opened: "
                + "; ".join(f"{o['claim']} ({o['reason']})" for o in note["opened"])
                + "."
            )
        if note.get("not_known"):
            text += " Not known: " + " ".join(note["not_known"])
        kind = "fraud_flag" if note["flag"] else "evidence"
        rows.append(_row(f"review-note:{claim}", kind, "review_assistant", text))
    elif state.get("settled_review"):
        rows.append(
            _row(
                f"review-note:{claim}",
                "evidence",
                "review_assistant",
                f"Fixed checks: {state['settled_review']}",
            )
        )
    cap = max((result or {}).get("over_cap", 0), (note or {}).get("over_cap", 0))
    if cap:  # T33: the claim is marked "over the limit, needs a person"
        rows.append(
            _row(
                f"needs-person:over-budget:{claim}",
                "evidence",
                "needs_person",
                f"Over the limit, needs a person: this claim's assistants reached {cap:,} tokens."
                " No more AI calls for this claim; the lines above are what was found so far.",
            )
        )
    return rows


def _row(fid: str, kind: str, step: str, text: str) -> dict:
    return to_report({"id": fid, "kind": kind, "step": step, "text": text, "source": step})


def adjuster_page(state: AssistantsState, deps: AssistantDeps) -> dict:
    claim = state["claim"]
    rows = page_findings(state)
    for row in rows:
        report.save_findings(claim, [row], db=deps.report_db)
    ran = [s for s in ("file_assistant", "review_assistant") if s in state.get("steps_ran", [])]
    report.add_timeline(
        claim,
        [
            {
                "at": deps.today,
                "text": f"Storm file review: fixed checks, then {', '.join(ran) or 'no assistant'};"
                f" {len(rows)} lines for the adjuster.",
                "source": "storm assistants",
            }
        ],
        db=deps.report_db,
    )
    return _steps(PAGE_STEP)


def build(deps: AssistantDeps, checkpointer=None):
    g = StateGraph(AssistantsState)
    g.add_node("fixed_checks", partial(fixed_checks, deps=deps))
    g.add_node("file_assistant", partial(file_assistant_node, deps=deps), input_schema=FileInput)
    g.add_node(
        "review_assistant", partial(review_assistant_node, deps=deps), input_schema=ReviewInput
    )
    g.add_node("adjuster_page", partial(adjuster_page, deps=deps))
    g.add_edge(START, "fixed_checks")
    g.add_conditional_edges(
        "fixed_checks", route_checks, ["file_assistant", "review_assistant", "adjuster_page"]
    )
    g.add_edge("file_assistant", "adjuster_page")
    g.add_edge("review_assistant", "adjuster_page")
    g.add_edge("adjuster_page", END)
    return g.compile(checkpointer=checkpointer).with_config(recursion_limit=10)


def run_claim(deps: AssistantDeps, claim: str) -> dict:
    deps.budgets[claim] = ClaimBudget(deps.claim_token_cap)  # each run starts the count at 0
    return build(deps).invoke({"claim": claim})
