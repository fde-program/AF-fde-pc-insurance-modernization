"""The file assistant (T29, T37; Bea, 29 Dec): gets a storm file complete.

It runs after the fixed checks, on a file they couldn't settle. It works out what's missing,
looks in the file before it asks, and either drafts one request for one named thing to the
right person, says what it's waiting for, or tells the adjuster the file is ready.

Its reach is ``FileView`` only: this claim's papers that ``desk_may_read`` allows, people by
role, requests and replies so far. It never sees an older claim, a flag, the review assistant's
note, a hold reason, coverage, or a paper marked ``no``. Rules the code enforces:

- Rule 6: the policyholder is asked at most once a day and three times in all, only in a fixed
  template. Any other question, or any question to someone else, is drafted for the adjuster.
- Rule 7: a flagged claim gets no request until an adjuster has looked; the assistant is told
  only that the adjuster must look first, never why.
- On hold: nothing goes out and the assistant learns only "with the adjuster".
- Decided: nothing goes out at all.
- A photo waiting for a person's check is never asked for again and never opened.
- Nothing is sent from here. Drafts go to the adjuster's page; T37's send step does the rest.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.modernization.evidence_prompt import DECISION_WORDS
from app.storm_pipeline import assistant_loop
from app.storm_pipeline.addon import TODAY, FileView
from app.storm_pipeline.assistant_loop import AssistantModel, Run, ToolRefused, ToolSpec
from app.storm_pipeline.complete import PAPER_ITEM
from app.storm_pipeline.lookup import open_read_only
from app.storm_pipeline.request_draft import TEMPLATE
from app.storm_pipeline.send_request import NEVER, template_id

STEP = "file_assistant"
PER_DAY = 1
IN_ALL = 3
PHOTO_KINDS = ("photo", "photo_record")
REPAIR_KINDS = ("estimate", "invoice")
PHOTO_ITEMS = ("a photo", "a clearer photo")
OUTCOMES = ("ready", "waiting", "to_adjuster")
# The page's own filter (write.safe_text) blanks a whole line with any of these, so the
# assistant is refused first and rewrites, and the file's status is never lost.
PAGE_BLOCKED = (DECISION_WORDS, re.compile(r"\bfraud\w*", re.I))
NOT_NOW_HOLD = "With the adjuster. Nothing goes out until they lift this."
NOT_NOW_FLAG = "The adjuster has to look at this file before anything goes out. Draft nothing."
NOT_NOW_DECIDED = "This claim is decided. Nothing goes out from here."
# Bea, 30 Dec (RB-7911): when the adjuster's note says a picture is missing but the customer
# later writes about that same part, the two may disagree about what a picture shows. That is
# the adjuster's call: nobody is asked for a photo, and the file goes to them with both named.
# "None of the pictures is named for it", "no usable picture", "we need a picture of it": a
# no-word or need-word, then a picture word, in the same sentence.
COMMON_PART_WORDS = frozenset(
    "the of and over front back rear side main primary dwelling roof window windows wall door"
    " slope elevation line top".split()
)
PICTURE_MISSING = re.compile(
    r"\b(no|none|not|never|missing|need|needs|needed|without)\b[^.!?]{0,40}?\b(photo|picture)s?\b",
    re.I,
)

SYSTEM_PROMPT = """You complete storm damage files for Juniper Vale's claims desk.
A file is complete when the desk has what it needs to decide: a picture (a photo, or a written
record of a photo) that shows the reported damage, and a repair estimate or an invoice for it.

How to work:
- Start with asked_so_far and missing_by_rule. Then look in the file before you ask anyone:
  file_papers, then read_papers (ask for the papers you need together, up to five at once).
- missing_by_rule only checks that a paper of each kind exists. A picture counts only if it
  shows the reported damage. If an adjuster note says a picture doesn't show the damage, or
  asks for something, that thing is still missing even when the rules list nothing: don't
  finish ready.
- When the policyholder can't supply it (no pictures, away, no longer has it), ask whoever was
  there or has it: the partner whose crew attended, or a contractor who saw the damage, for one
  named thing (for example whether their crew took any pictures that night).
- A paper often says who has what. Ask the person who has it, for one named thing.
- Never ask the policyholder for something they have said they no longer have.
- If something only looks missing but a paper or picture already shows it, ask nobody. Finish
  ready, naming those papers in found_in; if missing_by_rule still lists it, finish to_adjuster
  with those papers in found_in instead.
- If an adjuster note says a picture is missing but the customer later wrote about that same
  part, the two may disagree about what a picture shows. Ask nobody for a photo: finish
  to_adjuster, naming the picture and the message in found_in, and say what they disagree on.
- If a request is already out and not answered, finish waiting: say what and since when.
- If the file is on hold, decided, or you can't tell, finish to_adjuster with the reason.
- draft_request makes one request. To the policyholder use item, worded exactly like
  "a photo of the back porch door" or "a repair estimate or an invoice". To anyone else
  use question: one short, polite question. Never mention coverage, payment, decisions or doubts.
- Use party keys like [partner] or [contractor 2] for people. Never guess a name.
- End every file with finish. State facts only."""


def _copies(text: str, notes: list[str], run: int = 6) -> bool:
    """True if text repeats ``run`` words in a row from any of the notes."""
    words = re.findall(r"[a-z0-9']+", text.lower())
    grams = {tuple(words[i : i + run]) for i in range(len(words) - run + 1)}
    for note in notes:
        nw = re.findall(r"[a-z0-9']+", note.lower())
        if any(tuple(nw[i : i + run]) in grams for i in range(len(nw) - run + 1)):
            return True
    return False


def _mentions(text: str, wanted: list[tuple[str, ...]]) -> bool:
    """True if the text holds one of the word runs, as whole words."""
    words = re.findall(r"[a-z]+", text.lower())
    return any(tuple(words[i : i + len(run)]) == run for run in wanted for i in range(len(words)))


def _part(text: str) -> str:
    return re.sub(r"[^a-z ]+", " ", text.lower()).strip()


@dataclass
class Draft:
    to: str
    text: str
    status: str  # "ready to send" (policyholder template, within limits) or "for the adjuster"
    item: str | None = None


@dataclass
class FileResult:
    submission_id: str
    outcome: str  # ready | waiting | to_adjuster
    why: str
    found_in: list[str] = field(default_factory=list)
    waiting_for: str | None = None
    drafts: list[Draft] = field(default_factory=list)
    run: Run | None = None


@dataclass
class FileAssistant:
    path: Path
    submission_id: str
    flagged: bool = False  # set by the graph from the fixed checks; the model never sees why
    today: str = TODAY
    held: bool | None = None  # None = read the pack's history; the graph passes our own holds
    photo_notes: Callable[[str], list[dict]] | None = None
    view: FileView = field(init=False)
    drafts: list[Draft] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        self.view = FileView(self.path, self.submission_id, today=self.today)
        with _closing(open_read_only(self.path)) as conn:
            row = conn.execute(
                "SELECT c.location, c.summary, c.status FROM claims c WHERE c.claim_number = ?",
                (self.view.claim_number,),
            ).fetchone()
        self.part, self.reported, self.claim_status = row["location"], row["summary"], row["status"]

    # -- what's happened so far

    def history(self) -> list[dict]:
        return self.view.asked_so_far()

    def on_hold(self) -> bool:
        if self.held is not None:
            return self.held
        return any(h["what"] == "on hold" for h in self.history())

    def decided(self) -> bool:
        return self.claim_status in ("APPROVED", "DENIED") or any(
            h["what"] == "decided" for h in self.history()
        )

    def _policyholder_asks(self) -> list[dict]:
        return [
            h
            for h in self.history()
            if h["what"] == "request sent" and h["who"] == "[policyholder]"
        ]

    def asks_left(self) -> int:
        return max(0, IN_ALL - len(self._policyholder_asks()))

    def asked_today(self) -> bool:
        return any(h["on"] == self.today for h in self._policyholder_asks())

    # -- tools

    def asked_so_far(self) -> dict:
        return {
            "history": self.history(),
            "policyholder_asks_left": self.asks_left(),
            "policyholder_asked_today": self.asked_today(),
        }

    def missing_by_rule(self) -> dict:
        papers = self.view.file_papers()
        kinds = {p["kind"] for p in papers}
        history = self.history()
        missing, notes = [], []
        if self.decided():
            notes.append(NOT_NOW_DECIDED)
        if self.on_hold():
            notes.append(NOT_NOW_HOLD)
        waiting_photo = any(h["what"].startswith("photo waiting") for h in history)
        if waiting_photo:
            notes.append(
                "A photo has arrived and is waiting for a person's check. Don't ask for one."
            )
        elif not kinds & set(PHOTO_KINDS):
            missing.append(f"a photo of the {_part(self.part)}")
        if not kinds & set(REPAIR_KINDS):
            missing.append(PAPER_ITEM)
        open_asks = _unanswered(history)
        return {
            "missing": missing,
            "requests_not_answered": open_asks,
            "notes": notes,
            "adjuster_notes": self.adjuster_notes(papers),
        }

    def adjuster_notes(self, papers: list[dict] | None = None) -> list[dict]:
        """The adjuster's own file notes the desk may read, in full (RB-7905).

        The rules only check that a paper of each kind exists; an adjuster note is where the
        desk says a paper doesn't do the job ("the photo shows where the porch was, not the
        damage"), so the assistant sees those notes next to the rules' answer.
        """
        papers = self.view.file_papers() if papers is None else papers
        ids = [p["id"] for p in papers if p["kind"] == "adjuster_note"]
        notes: list[dict] = []
        for start in range(0, len(ids), 5):
            notes += [
                {"id": n["id"], "on": n.get("dated"), "text": n.get("text")}
                for n in self.view.read_papers(ids[start : start + 5])
            ]
        return notes

    def picture_disagreement(self, papers: list[dict] | None = None) -> dict | None:
        """An adjuster note saying a picture is missing, and a later customer message about
        the same part (RB-7911), or None. Code finds the pair; the adjuster reads them."""
        papers = self.view.file_papers() if papers is None else papers
        part = re.findall(r"[a-z]+", (self.part or "").lower())
        # Two words in a row from the reported part ("back bedroom"), and each word that names
        # a place on its own ("bedroom"), not a word most storm messages hold ("roof", "front").
        wanted = list(zip(part, part[1:], strict=False))
        wanted += [(w,) for w in part if w not in COMMON_PART_WORDS]
        if not wanted:
            return None
        for note in self.adjuster_notes(papers):
            if not note["on"] or not PICTURE_MISSING.search(note["text"] or ""):
                continue
            later = [
                p["id"]
                for p in papers
                if p["kind"] == "customer_message" and (p.get("arrived") or "") > note["on"]
            ]
            if not later:
                continue
            about = [
                n["id"]
                for n in self.view.read_papers(later[:5])
                if _mentions(n.get("text") or "", wanted)
            ]
            if about:
                return {"adjuster_note": note["id"], "customer_messages": about}
        return None

    def photo_notes_tool(self) -> list[dict]:
        if self.photo_notes is not None:
            return self.photo_notes(self.submission_id)
        return [
            {"id": p["id"], "look": "no saved photo look; a written photo record is a paper"}
            for p in self.view.file_papers()
            if p["kind"] == "photo"
        ]

    def draft_request(self, to: str, item: str | None = None, question: str | None = None) -> dict:
        if self.decided():
            raise ToolRefused(NOT_NOW_DECIDED)
        if self.on_hold():
            raise ToolRefused(NOT_NOW_HOLD)
        if self.flagged:
            raise ToolRefused(NOT_NOW_FLAG)
        parties = {p["party"] for p in self.view.people_on_claim()}
        if to not in parties:
            raise ToolRefused("Use a party key from people_on_claim, like [partner].")
        if len(self.drafts) >= 1:
            raise ToolRefused("One request per file per run. Finish now.")
        if to == "[policyholder]":
            if not item or template_id(item) is None:
                raise ToolRefused(
                    "To the policyholder, give item only, worded like 'a photo of the back porch"
                    " door' or 'a repair estimate or an invoice'."
                )
            text = TEMPLATE.format(submission_id=self.submission_id, item=item)
            clash = self.picture_disagreement() if item.startswith(PHOTO_ITEMS) else None
            if clash:
                messages = ", ".join(clash["customer_messages"])
                raise ToolRefused(
                    f"The adjuster's note {clash['adjuster_note']} says a picture is missing, but"
                    f" the customer later wrote about this part ({messages})."
                    " That's the adjuster's call: ask nobody. Finish to_adjuster, name the picture"
                    " and the message in found_in, and say what they disagree on."
                )
            if self.asks_left() == 0:
                raise ToolRefused(
                    "The policyholder has been asked three times, the most allowed. Ask whoever"
                    " the last answer points to, or finish to_adjuster."
                )
            if self.asked_today():
                raise ToolRefused(
                    "The policyholder was already asked today. Nothing more goes to them today;"
                    " finish waiting."
                )
            draft = Draft(to, text, "ready to send", item)
        else:
            words = (question or "").strip()
            if not 8 <= len(words) <= 400:
                raise ToolRefused("Give one short question, under 400 characters.")
            _page_safe(words)
            if NEVER.search(words):
                raise ToolRefused(
                    "Leave out coverage, payment, decisions and doubts; ask only for the thing."
                )
            self.view.redactor.check(words)  # no personal detail in what we'd send
            if _copies(words, [n["text"] or "" for n in self.adjuster_notes()]):
                raise ToolRefused(
                    "Don't copy the adjuster's file notes into a request. Ask in your own words"
                    " for the one thing."
                )
            draft = Draft(to, words, "for the adjuster")
        self.drafts.append(draft)
        return {"drafted": True, "to": draft.to, "status": draft.status}

    def finish(
        self,
        outcome: str,
        why: str,
        found_in: list[str] | None = None,
        waiting_for: str | None = None,
    ) -> dict:
        if outcome not in OUTCOMES:
            raise ToolRefused(f"outcome is one of {', '.join(OUTCOMES)}")
        if not why or len(why) > 600:
            raise ToolRefused("Give the reason in one or two sentences.")
        known = {p["id"] for p in self.view.file_papers()}
        found = list(found_in or [])
        if any(paper not in known for paper in found):
            raise ToolRefused("found_in may only name papers listed by file_papers.")
        if outcome == "ready" and self.missing_by_rule()["missing"]:
            # Strict: code can't tell whether a named paper really stands in for a missing item,
            # so a file the rules still find short goes to the adjuster with the papers named.
            raise ToolRefused(
                "The rules still find something missing, so the file can't be ready. Finish"
                " to_adjuster and name the papers you think show it in found_in, or waiting."
            )
        if outcome == "ready" and self.picture_disagreement():
            raise ToolRefused(
                "An adjuster note says a picture is missing and the customer later wrote about"
                " this part. That's the adjuster's call: finish to_adjuster and name the picture"
                " and the message in found_in."
            )
        if outcome == "waiting" and not (waiting_for or self.drafts):
            raise ToolRefused("Say what you're waiting for, and since when, in waiting_for.")
        _page_safe(why, waiting_for)
        return {
            "outcome": outcome,
            "why": self.view.redactor.safe(why),
            "found_in": found,
            "waiting_for": self.view.redactor.safe(waiting_for) if waiting_for else None,
        }

    def tools(self) -> list[ToolSpec]:
        v = self.view
        ids = {"type": "array", "items": {"type": "string"}, "maxItems": 5}
        empty = {"type": "object", "properties": {}}
        return [
            ToolSpec(
                "asked_so_far",
                "Requests already sent and replies received, with dates, how many asks of the"
                " policyholder are left, and whether they were asked today.",
                empty,
                self.asked_so_far,
            ),
            ToolSpec(
                "missing_by_rule",
                "What the fixed completeness rules still find missing, requests not answered,"
                " and notes (on hold, decided, photo waiting for a check).",
                empty,
                self.missing_by_rule,
            ),
            ToolSpec(
                "file_papers",
                "This claim's papers you may read: id, kind, title, who sent it, dates.",
                empty,
                v.file_papers,
            ),
            ToolSpec(
                "read_papers",
                "The text of up to five papers at once, by id. Personal details are taken out.",
                {"type": "object", "properties": {"ids": ids}, "required": ["ids"]},
                v.read_papers,
            ),
            ToolSpec(
                "photo_notes",
                "What the photo look already said about each cleared photo.",
                empty,
                self.photo_notes_tool,
            ),
            ToolSpec(
                "people_on_claim",
                "Who is on the claim, by role and party key. No contact details.",
                empty,
                v.people_on_claim,
            ),
            ToolSpec(
                "draft_request",
                "Draft one request for one named thing to one party. To [policyholder] give"
                " item (a fixed wording); to anyone else give question. Nothing is sent here.",
                {
                    "type": "object",
                    "properties": {
                        "to": {"type": "string"},
                        "item": {"type": "string"},
                        "question": {"type": "string"},
                    },
                    "required": ["to"],
                },
                self.draft_request,
            ),
            ToolSpec(
                "finish",
                "End the file: ready (with found_in when the rules thought something was"
                " missing), waiting (with waiting_for), or to_adjuster (with why).",
                {
                    "type": "object",
                    "properties": {
                        "outcome": {"type": "string", "enum": list(OUTCOMES)},
                        "why": {"type": "string"},
                        "found_in": {"type": "array", "items": {"type": "string"}},
                        "waiting_for": {"type": "string"},
                    },
                    "required": ["outcome", "why"],
                },
                self.finish,
                final=True,
            ),
        ]

    def opening(self) -> str:
        return (
            f"Storm report {self.submission_id}. Loss date {self.view.loss_date}. Today is"
            f" {self.today}.\nReported part: {self.view.redactor.safe(self.part)}.\n"
            f"What was reported: {self.view.redactor.safe(self.reported)}"
        )

    def run(self, model: AssistantModel | None, **limits) -> FileResult:
        result = assistant_loop.run_assistant(
            model, SYSTEM_PROMPT, self.opening(), self.tools(), **limits
        )
        if result.finished and result.outcome:
            out = result.outcome
            return FileResult(
                self.submission_id,
                out["outcome"],
                out["why"],
                out["found_in"],
                out["waiting_for"],
                self.drafts,
                result,
            )
        return FileResult(
            self.submission_id,
            "to_adjuster",
            f"The file assistant stopped: {result.stop}. The adjuster has what the checks found.",
            drafts=self.drafts,
            run=result,
        )


def _page_safe(*texts: str | None) -> None:
    for text in texts:
        for pattern in PAGE_BLOCKED:
            hit = pattern.search(text or "")
            if hit:
                raise ToolRefused(
                    f"Rewrite without the word '{hit.group(0)}'. State facts only, without words"
                    " like paid, covered, excluded, approve, deny or settle; the adjuster decides."
                )


def _unanswered(history: list[dict]) -> list[dict]:
    """Requests with no reply from the same person after them."""
    out = []
    for i, h in enumerate(history):
        if h["what"] != "request sent":
            continue
        later = [x for x in history[i + 1 :] if x["who"] == h["who"]]
        if not any(x["what"] == "reply received" for x in later) and not any(
            x["what"] == "request sent" for x in later
        ):
            out.append({"to": h["who"], "asked": h["text"], "since": h["on"]})
    return out


class _closing:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def __enter__(self) -> sqlite3.Connection:
        return self.conn

    def __exit__(self, *_exc) -> None:
        self.conn.close()
