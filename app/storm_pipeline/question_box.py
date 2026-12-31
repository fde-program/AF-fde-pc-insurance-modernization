"""T35: the adjuster questions a flagged claim (step 19, the one agent; due Tue 5 Jan).

Part 1 is plain code and never calls a model:

- ``flags`` lists a claim's findings; a claim with none says "nothing flagged".
- ``flag_panel`` shows one flag: its rule, the values it compared and the source papers, each
  with its fields (number, firm, total, date written, date it arrived). For RB-7833's invoice
  flag that is both copies of INV-3105, both totals and the days they arrived.
- Rejecting a flag uses the client's ``report.reject`` (who, when and why are kept; a flag goes
  back to its step at most twice). Who comes from the app's sign-in; see
  app/routes/storm_flags.py.

Part 2, ``QuestionBox``, is one agent on the storm tool loop (``assistant_loop``) with
read-only tools only: the claim's findings, its papers' fields, past claims on the policy,
work records and maker notices. Rules the code enforces:

- Tools return ids and fixed facts only: no name, address, narrative, paper body or reply text.
  Every result is checked by the claim's ``Redactor`` and fails closed.
- Past claims give number, date, cause and location group only: never a status, decision
  reason, summary or amount. A limit is read only through ``coverage_view`` (by way of
  ``required_coverage_note``): one that never came over reads with the client's exact sentence
  (claim 250902), never $0. The legacy case reference is never selected, so ``AS400-000000``
  is never matched or returned.
- No tool writes, sends or decides. Asking about another claim is refused before anything is
  read; an unknown tool is refused by the loop and runs nothing.
- Who is asking comes from the sign-in and is never a tool argument or put in the prompt.
- The answer must name sources it was shown. It is withheld, with a plain line instead, if it
  uses decision or status words or holds a policyholder detail.
- With no model configured the box says the AI isn't available; Part 1 still works.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from app.domain import Actor, Role
from app.modernization.evidence_prompt import AS400_REF, DECISION_WORDS, required_coverage_note
from app.storm_pipeline import assistant_loop, facts, parts
from app.storm_pipeline.assistant_loop import AssistantModel, ToolRefused, ToolSpec
from app.storm_pipeline.checks import dollars
from app.storm_pipeline.checks.history import notice_hits
from app.storm_pipeline.lookup import DeskUnavailable, claim_for_submission, open_read_only
from app.storm_pipeline.redact import Redactor, redactor_for
from app.storm_pipeline.tools import report

STEP = "question_box"
MAX_LOOKUPS = 8
TOKEN_BUDGET = 40_000
NOTHING_FLAGGED = "Nothing flagged on this claim, so there is nothing to ask about."
AI_OFF = (
    "The AI isn't available right now, so questions are off. The flag panel still shows each"
    " flag's rule, values and papers."
)
OVER_BUDGET = (
    "The AI's budget for this claim is used up, so questions are off. The flag panel still"
    " shows each flag's rule, values and papers."
)
STOPPED = (
    "The AI couldn't answer this question ({why}). Nothing was changed. The flag panel shows"
    " each flag's rule, values and papers."
)
WITHHELD = (
    "The answer was held back because it didn't meet the desk's wording rules (facts only, no"
    " decision or status words, no personal details). The flag panel shows the facts."
)
ASK_WITHOUT_DETAILS = (
    "Please ask again without names, addresses, contact details or old-system references."
)
OTHER_CLAIM = "This box answers about {claim} only. Nothing was read."
# Status words a past claim's outcome would use; an answer with any of them is withheld.
STATUS_WORDS = re.compile(
    r"\b(approved|denied|declined|decided|closed|settled|withdrawn|reopened|status"
    r"|under review|still open|open claim)\b",
    re.IGNORECASE,
)
DOC_ID = re.compile(r"\bJVM-EV-\d+\b")
SYSTEM_PROMPT = """You answer an adjuster's follow-up question about one flagged storm claim.
- Use the tools to look up facts: the claim's findings, its papers' fields, past claims on the
  policy, work records and maker notices. Look up only what the question needs.
- End by calling answer once: a few plain sentences of facts, and the ids you used as sources
  (finding ids, paper ids, claim numbers, work ids, notice ids).
- State facts only. Never say whether anything should be approved, denied, paid or settled,
  never give a claim's status or outcome, and never say what anyone intended. The adjuster
  decides.
- You can't change anything or contact anyone. Ask only about this claim."""


@dataclass(frozen=True)
class Places:
    """Where the box reads from. Every place is opened read-only."""

    fixtures: Path
    report_db: Path
    desk_db: Path | None = None
    store_path: Path | None = None


class NotAStormClaim(LookupError):
    pass


# ---- Part 1: plain code, no model ---------------------------------------------------------


def _report(places: Places, claim: str) -> dict:
    rep = facts.report_for(facts.storm_files(places.fixtures), claim)
    if rep is None:
        raise NotAStormClaim(f"{claim} is not a storm claim.")
    return rep


def _as_of(places: Places, claim: str) -> str | None:
    """The latest date the claim's events reached, read-only; None if never run."""
    if places.store_path is None or not Path(places.store_path).exists():
        return None
    conn = sqlite3.connect(f"file:{Path(places.store_path).resolve()}?mode=ro", uri=True)
    try:
        row = conn.execute("SELECT as_of FROM claim_as_of WHERE claim = ?", (claim,)).fetchone()
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()
    return row[0] if row else None


def _paper_fields(paper: dict) -> dict:
    total = paper["total_cents"]
    return {
        "id": paper["document_id"],
        "kind": paper["kind"],
        "number": paper["number"],
        "issued_by": paper["issued_by"],
        "total": dollars(total) if total is not None else None,
        "dated": paper["dated"],
        "arrived": paper["arrives_on"],
        "corrected_date": paper["corrected_date"],
    }


def _all_papers(places: Places, claim: str) -> list[dict]:
    files = facts.storm_files(places.fixtures)
    return facts.papers_on_file(files, claim, _as_of(places, claim))


def flags(places: Places, claim: str) -> dict:
    """The claim's findings, plainly: rule, kind, status and source. No model call."""
    _report(places, claim)
    view = report.claim_view(claim, db=places.report_db)
    items = [
        {
            "id": f["id"],
            "rule": f["id"].split(":", 1)[0],
            "kind": f["kind"],
            "text": f["text"],
            "source": f["source"],
            "status": f["status"],
        }
        for f in view["findings"]
    ]
    return {"claim": claim, "flags": items, "line": None if items else NOTHING_FLAGGED}


def flag_panel(places: Places, claim: str, finding_id: str) -> dict:
    """One flag: its rule, the values it compared and the source papers, with no model call.

    The papers are the ones the flag names (its source and every paper id in its text), each
    with its fields, so a same-number flag shows every copy, its total and the day it arrived.
    """
    _report(places, claim)
    view = report.claim_view(claim, db=places.report_db)
    found = next((f for f in view["findings"] if f["id"] == finding_id), None)
    if found is None:
        raise LookupError(f"No flag {finding_id} on {claim}.")
    named = list(dict.fromkeys([*DOC_ID.findall(found["step_text"]), found["source"]]))
    by_id = {
        p["document_id"]: p
        for p in facts.papers_on_file(facts.storm_files(places.fixtures), claim, None)
    }
    papers = [_paper_fields(by_id[d]) for d in named if d in by_id]
    compared = [
        {"paper": p["id"], "total": p["total"], "arrived": p["arrived"]}
        for p in papers
        if p["total"] is not None
    ]
    return {
        "claim": claim,
        "id": found["id"],
        "rule": found["id"].split(":", 1)[0],
        "kind": found["kind"],
        "step": found["step"],
        "text": found["text"],
        "source": found["source"],
        "status": found["status"],
        "returns": found["returns"],
        "compared": compared,
        "papers": papers,
        "history": [
            {
                "action": h["action"],
                "by": h["decided_by"],
                "at": h["at"],
                "reason": h["reason"],
                "returned": h["returned"],
            }
            for h in found["history"]
        ],
    }


# ---- Part 2: the question box ---------------------------------------------------------------


@dataclass
class Answer:
    text: str
    sources: list[str] = field(default_factory=list)
    tool_calls: list[str] = field(default_factory=list)  # the tools that ran, in order
    stop: str | None = None
    withheld: bool = False
    available: bool = True


def _fixture_redactor(places: Places, policy_number: str) -> Redactor:
    rows = facts.storm_files(places.fixtures)["policies"].get(policy_number) or [{}]
    row = rows[-1]
    return Redactor(
        holder_name=row.get("holder_name", ""),
        property_address=row.get("property_address", ""),
        policy_number=policy_number,
    )


@dataclass
class QuestionBox:
    places: Places
    claim: str
    asker: Actor  # from the sign-in; never a tool argument, never in the prompt
    reads: int = field(init=False, default=0)  # how many look-ups read anything
    seen: set[str] = field(init=False, default_factory=set)

    def __post_init__(self) -> None:
        if self.asker.role != Role.ADJUSTER:
            raise PermissionError("Only an adjuster can question a flagged claim.")
        rep = _report(self.places, self.claim)
        self.policy_number = rep.get("polNo", "")
        self.loss_date = facts.loss_date(rep)
        self.group = parts.location_group(rep.get("lossLoc", ""))
        self.claim_number: str | None = None
        self.redactor = _fixture_redactor(self.places, self.policy_number)
        if self.places.desk_db is not None:
            try:
                found = claim_for_submission(self.places.desk_db, self.claim)
            except DeskUnavailable:
                found = None
            if found is not None and found.status == "found":
                self.claim_number = found.claim_number
                conn = open_read_only(self.places.desk_db)
                try:
                    self.redactor = redactor_for(conn, self.claim)
                except (sqlite3.OperationalError, LookupError):
                    pass  # no people list loaded: the policy's own redactor stands
                finally:
                    conn.close()

    # -- guards

    def _this_claim(self, claim: str | None) -> None:
        if claim and claim not in (self.claim, self.claim_number):
            raise ToolRefused(OTHER_CLAIM.format(claim=self.claim))

    def _checked(self, value):
        """Every result goes through the claim's personal-details check; it fails closed."""
        self.redactor.check(json.dumps(value, ensure_ascii=False))
        return value

    # -- tools (read-only)

    def claim_findings(self, claim: str | None = None) -> list[dict]:
        self._this_claim(claim)
        self.reads += 1
        out = []
        for f in report.claim_view(self.claim, db=self.places.report_db)["findings"]:
            self.seen.add(f["id"])
            self.seen.add(f["source"])
            out.append(
                {
                    "id": f["id"],
                    "rule": f["id"].split(":", 1)[0],
                    "kind": f["kind"],
                    "text": f["step_text"],  # the step's own words, never an adjuster's edit
                    "source": f["source"],
                    "status": f["status"],
                }
            )
        return self._checked(out)

    def paper_fields(self, claim: str | None = None) -> list[dict]:
        self._this_claim(claim)
        self.reads += 1
        papers = [_paper_fields(p) for p in _all_papers(self.places, self.claim)]
        self.seen.update(p["id"] for p in papers)
        return self._checked(papers)

    def past_claims(self, claim: str | None = None) -> list[dict]:
        self._this_claim(claim)
        self.reads += 1
        before = self.loss_date or "9999-12-31"
        rows = self._desk_past(before) if self.claim_number else None
        if rows is None:
            files = facts.storm_files(self.places.fixtures)
            rows = [
                {
                    "claim_number": r["claim_number"],
                    "incident_date": r["incident_date"],
                    "cause": r.get("cause", ""),
                    "location": r.get("location", ""),
                    "snapshot": r.get("snapshot"),
                }
                for r in files["past"]
                if r["policy_number"] == self.policy_number and r["incident_date"] < before
            ]
        out = []
        for r in rows:
            item = {
                "claim": r["claim_number"],
                "date": r["incident_date"],
                "cause": r["cause"],
                "location_group": parts.location_group(r["location"] or ""),
            }
            note = _limit_note(r["snapshot"])
            if note:
                item["coverage"] = note
            out.append(item)
            self.seen.add(r["claim_number"])
        return self._checked(out)

    def _desk_past(self, before: str) -> list[dict] | None:
        """Other desk claims on this policy up to the loss date. Status, reason, summary,
        amount and the legacy case reference are never selected."""
        try:
            conn = open_read_only(self.places.desk_db)
        except DeskUnavailable:
            return None
        try:
            rows = conn.execute(
                "SELECT c.claim_number, c.incident_date, c.loss_type, c.location,"
                " c.coverage_snapshot_json FROM claims c JOIN policies p ON p.id = c.policy_id"
                " WHERE p.policy_number = ? AND c.incident_date <= ? AND c.claim_number != ?"
                " ORDER BY c.incident_date, c.claim_number",
                (self.policy_number, before, self.claim_number),
            ).fetchall()
        except sqlite3.OperationalError:
            return None
        finally:
            conn.close()
        return [
            {
                "claim_number": r["claim_number"],
                "incident_date": r["incident_date"],
                "cause": r["loss_type"] or "",
                "location": r["location"] or "",
                "snapshot": r["coverage_snapshot_json"],
            }
            for r in rows
        ]

    def work_records(self, claim: str | None = None) -> list[dict]:
        self._this_claim(claim)
        self.reads += 1
        files = facts.storm_files(self.places.fixtures)
        out = [
            {
                "work": r["work_id"],
                "done_on": r["done_on"],
                "kind": r["kind"],
                "batch": r["batch_id"],
            }
            for r in files["work"]
            if r["policy_number"] == self.policy_number
        ]
        self.seen.update(w["work"] for w in out)
        return self._checked(out)

    def maker_notices(self, claim: str | None = None) -> list[dict]:
        self._this_claim(claim)
        self.reads += 1
        files = facts.storm_files(self.places.fixtures)
        out = []
        for w in files["work"]:
            if w["policy_number"] != self.policy_number:
                continue
            for notice_id, chain in notice_hits(files, w["batch_id"], self.group):
                notice = files["notices"][notice_id]
                out.append(
                    {
                        "notice": notice_id,
                        "maker": notice["maker"],
                        "issued_on": notice["issued_on"],
                        "work": w["work_id"],
                        "work_done_on": w["done_on"],
                        "batch_chain": chain,
                        "same_part_group_as_report": True,
                    }
                )
                self.seen.update({notice_id, w["work_id"]})
        return self._checked(out)

    def answer(self, text: str, sources: list[str] | None = None) -> dict:
        text = str(text or "").strip()
        sources = [str(s) for s in sources or [] if str(s).strip()]
        if not text or not sources:
            raise ToolRefused("Give the answer and at least one source id you were shown.")
        if any(s not in self.seen for s in sources):
            raise ToolRefused("A source isn't one you were shown. Use ids from the tools.")
        return {"text": text, "sources": sources}

    def tools(self) -> list[ToolSpec]:
        only_this = {
            "type": "object",
            "properties": {"claim": {"type": "string", "description": "This claim only."}},
        }
        return [
            ToolSpec(
                "claim_findings",
                "This claim's findings: id, rule, kind, text, source, status.",
                only_this,
                self.claim_findings,
            ),
            ToolSpec(
                "paper_fields",
                "This claim's papers' fields: id, kind, number, firm, total, dated, arrived."
                " No paper text.",
                only_this,
                self.paper_fields,
            ),
            ToolSpec(
                "past_claims",
                "Other claims on this policy: claim number, date, cause, location group only.",
                only_this,
                self.past_claims,
            ),
            ToolSpec(
                "work_records",
                "Work records on this policy: work id, date, kind of work, batch.",
                only_this,
                self.work_records,
            ),
            ToolSpec(
                "maker_notices",
                "Active maker notices on the batches in this policy's work records, for the"
                " reported part's group.",
                only_this,
                self.maker_notices,
            ),
            ToolSpec(
                "answer",
                "End with the answer: a few sentences of facts and the source ids you used.",
                {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "sources": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["text", "sources"],
                },
                self.answer,
                final=True,
            ),
        ]

    def ask(self, model: AssistantModel | None, question: str) -> Answer:
        if not report.claim_view(self.claim, db=self.places.report_db)["findings"]:
            return Answer(NOTHING_FLAGGED, available=False)
        if model is None:
            return Answer(AI_OFF, available=False, stop=assistant_loop.NO_MODEL)
        cleaned = self.redactor.clean(question or "")
        if (
            not cleaned
            or self.redactor.leftovers(cleaned)
            or AS400_REF.search(question or "")
            or cleaned != re.sub(r"\s+", " ", question or "").strip()
        ):
            return Answer(ASK_WITHOUT_DETAILS, available=True, stop="question refused")
        opening = (
            f"Storm report {self.claim}. Loss date {self.loss_date}. Reported part group:"
            f" {self.group}.\nThe adjuster asks: {cleaned}"
        )
        run = assistant_loop.run_assistant(
            model,
            SYSTEM_PROMPT,
            opening,
            self.tools(),
            max_lookups=MAX_LOOKUPS,
            token_budget=TOKEN_BUDGET,
        )
        calls = [step["tool"] for step in run.lookups if not step.get("refused")]
        if run.stop == assistant_loop.OVER_BUDGET:
            return Answer(OVER_BUDGET, tool_calls=calls, stop=run.stop, available=False)
        if not (run.finished and run.outcome):
            return Answer(STOPPED.format(why=run.stop), tool_calls=calls, stop=run.stop)
        text = run.outcome["text"]
        if not answer_is_clean(text, self.redactor):
            return Answer(WITHHELD, tool_calls=calls, stop=run.stop, withheld=True)
        return Answer(text, run.outcome["sources"], calls, run.stop)


def answer_is_clean(text: str, redactor: Redactor) -> bool:
    """Facts only: no decision word, no status word, no personal detail, no AS400 reference."""
    return not (
        DECISION_WORDS.search(text)
        or STATUS_WORDS.search(text)
        or AS400_REF.search(text)
        or redactor.leftovers(text)
    )


def _limit_note(snapshot) -> str | None:
    """The client's sentence for a limit that never came over, via coverage_view; never $0."""
    try:
        data = json.loads(snapshot) if isinstance(snapshot, str) else snapshot
        return required_coverage_note(data) if data else None
    except (ValueError, TypeError):
        return None
