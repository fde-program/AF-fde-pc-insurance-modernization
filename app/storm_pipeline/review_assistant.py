"""The review assistant (T31 with T35's look-ups; Bea, 29 Dec): follows up what doesn't add up.

It runs after the fixed checks, apart from the file assistant, and ends with a note for the
adjuster only: what doesn't match or what cleared it, each point with its source, and what
isn't known. It has no tool to contact anyone, draft a customer message or change a claim.

Rules the code enforces:

- Every point in the note names at least one source it was shown (a paper, an older claim, a
  repair record, the policy). A point with no source, or a source it never saw, is refused.
- The note never uses decision words (approve, deny, pay), never "fraud", and never says what
  anyone intended. Refused notes go back to the model to rewrite.
- Older claims open one at a time, reason first; the reason is kept with the look-up.
- Coverage is read only through ``coverage_view`` on the claim's frozen snapshot. A limit that
  never came over reads "not migrated" with the client's exact sentence, never $0.
- ``AS400-000000`` is never selected or matched (it never leaves ``addon.py``).
- Business names come back into the note for the adjuster; the policyholder's name never does.
- The worries are listed by a separate short step (30 Dec) that reads only the finished note,
  with a fresh context: on 30 Dec the long review found the repeated estimate and the window
  billed but not fitted, yet left its own worries list empty in 12 of 12 possible-fraud runs.
  The step may cite only sources the note cites. If it stops, the note's own worries stand.
- A source never both shows and clears the same worry (31 Dec: on RB-7916 the step listed the
  contractor's report, one window fitted and two billed, as what *cleared* the worry, though the
  note says the invoice "does not match" it). A clearing source the note cites where it says
  something doesn't match gets one push-back; the same list sent again is accepted, so a paper
  that really explains it (RB-7904's visit record) isn't blocked.
- The model doesn't set the flag (29 Dec, after runs where the same file flagged one run and
  not the next). It lists each worry with its kind, the sources that show it doesn't match, and
  the sources that clear it, if any. Code sets the flag: some worry of a kind that matters
  (``FLAG_KINDS``), shown by a source, and not cleared. A mix-up never flags; a worry nothing
  shows goes to "not known" instead.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.legacy.coverage import UnknownCoverageShape, coverage_view
from app.modernization.chunking import RedactionError, redact_policy_document
from app.modernization.evidence_prompt import DECISION_WORDS, required_coverage_note
from app.storm_pipeline import assistant_loop
from app.storm_pipeline.addon import TODAY, ReviewView
from app.storm_pipeline.assistant_loop import AssistantModel, Run, ToolRefused, ToolSpec
from app.storm_pipeline.config import FIXTURES_DIR, STORM_DATE
from app.storm_pipeline.lookup import open_read_only

STEP = "review_assistant"
POLICY_DOCS = FIXTURES_DIR / "storm_addon" / "data" / "policy_documents"
WORDING_SECTIONS = ("Perils insured against", "Exclusions", "Conditions", "amendatory")
MONEY_KINDS = ("estimate", "invoice")
NOT_ALLOWED_WORDS = re.compile(
    r"\b(fraud\w*|scam\w*|fake\w*|lie|lied|lying|liar|dishonest\w*|intend\w*|intention\w*"
    r"|on purpose|deliberate\w*|approv\w*|den(y|ied|ial)|pay|paid out|payment|settle\w*"
    r"|should be (paid|covered))\b",
    re.IGNORECASE,
)
# "paid" alone is a fact older papers state ("the 2025 estimate was paid"); allowed.

FLAG_KINDS = (
    "same work on an older claim",
    "damage older than the storm",
    "billed work not shown done",
    "photo differs from the home on file",
)
MIX_UP_KINDS = (
    "paper from another job or claim",
    "same loss reported twice",
)
WORRY_KINDS = (*FLAG_KINDS, *MIX_UP_KINDS, "price or size question", "other")

# A note point that says something doesn't match: its sources show a worry, so naming one as
# what clears it is checked once (31 Dec, RB-7916). "do not conflict" is not a mismatch.
MISMATCH = re.compile(
    r"\b(?:does|do|did)(?: not|n't) match\b|\bmismatch|\bcontradict|\bconflicts? with\b"
    r"|\bdiffers? from\b|\bnot the same as\b",
    re.I,
)
# "does not contradict", "doesn't conflict with", "no mismatch" say the opposite (Codex, 31 Dec).
_NEGATED_BEFORE = re.compile(r"(?:\bnot|n't|\bno|\bnever|\bwithout)(?:\s+\w+){0,2}\s*$", re.I)


def says_mismatch(text: str) -> bool:
    """True when the text says something doesn't match, not that it doesn't contradict."""
    for m in MISMATCH.finditer(text):
        if re.match(r"(?:does|do|did)", m.group(0), re.I):  # its "not" is part of the match
            return True
        if not _NEGATED_BEFORE.search(text[max(0, m.start() - 30) : m.start()]):
            return True
    return False


WORDS_TO_AVOID = (
    "Don't use approve, deny, decline, reject, pay, paid, payment, owed, covered, excluded,"
    " exclusion, settle, recommend, eligible, fraud, fake, intend or deliberate. Refer to policy"
    " wording by its section and what it says (for example: the Section I wording on wear and"
    " rot)."
)

SYSTEM_PROMPT = (
    """You review storm damage files for Juniper Vale's claims desk, for the adjuster.
Your job: follow up anything that doesn't add up, and either find what explains it or set out
clearly what doesn't match. Most files are honest; a worry with a good explanation is cleared.

How to work:
- Start with open_checks and file_papers. Read the papers you need together (up to five).
- Compare photos and papers with each other, with older claims on this home and with repair
  records. Never judge whether a photo is made up; compare it with what else is on file.
  Season, plants, light and blurred patches are not evidence.
- Open an older claim only when there is a reason (same part of the house, same contractor,
  same amount). Give the reason; one older claim at a time.
- Check the policy as it stood on the loss date when wording matters (wear, rot, earlier damage).
- End with write_note. You don't decide whether the file is flagged; you list each worry you
  followed up, and code works it out. For each worry give:
  - kind: one of """
    + "; ".join(WORRY_KINDS)
    + """.
    A paper with another job number, another address or another claim's work is "paper from
    another job or claim"; one loss sent in twice is "same loss reported twice". Those are
    mix-ups: say what doesn't belong and which paper shows the right figure.
  - shown_by: the sources that show something doesn't match. Leave it empty if nothing on file
    contradicts the story and you just couldn't settle it.
  - cleared_by and how_cleared: the sources, and one sentence, that explain it (a corrected
    paper, a later contractor report, a repair record after the older claim, the other report
    of the same storm, a sample the adjuster saw). Leave them empty if nothing explains it.
- Before you write the note, read the later papers that could clear each worry (contractor
  reports, adjuster notes, repair records, replies).
- Each point says what you found and names its sources (paper ids, claim numbers, work ids,
  "policy" for limits, or a wording section's source such as "policy:Section I: Exclusions").
  List what you couldn't establish in not_known.
- State facts only. Never say what anyone intended. You do not contact anyone; the note goes to
  the adjuster only.
- Words: """
    + WORDS_TO_AVOID
    + """
- Use party keys like [contractor] for people. Never guess a name."""
)


WORRY_TOKEN_BUDGET = 20_000  # one note in, one short list out; about a fifth of a cent on Haiku

WORRY_PROMPT = (
    """You read one finished review note on a storm damage file, written for the adjuster.
Your only job: list each worry the note followed up, then call list_worries once.

- A point that says something doesn't match (the same work or total as an older claim, damage
  that looks older than the storm, work billed but not shown done, a photo that differs from the
  home on file) is a worry with shown_by: the sources the note gives for it.
- If the note says what explains it (a later contractor report, a repair record after the older
  claim, the other report of the same loss, a corrected paper), put those sources in cleared_by
  and one sentence in how_cleared.
- A paper that shows the mismatch (work not done, older damage, a repeated total) goes in
  shown_by, never in cleared_by. cleared_by is only for a paper that explains why it is fine.
- A paper with another job number, address or claim's work is "paper from another job or claim";
  one loss sent in twice is "same loss reported twice". Those are mix-ups.
- kind is one of: """
    + "; ".join(WORRY_KINDS)
    + """.
- Use only source ids that appear in the note. Add nothing the note doesn't say. If the note
  followed up nothing, send an empty list.
- Words: """
    + WORDS_TO_AVOID
)


@dataclass
class ReviewNote:
    submission_id: str
    flag: bool  # set by code from the worries, never by the model
    points: list[dict]  # {"text", "sources"}, business names restored for the adjuster
    not_known: list[str]
    worries: list[dict] = field(default_factory=list)  # see write_note
    opened: list[dict] = field(default_factory=list)  # {"claim", "reason"}
    stopped: str | None = None
    run: Run | None = None
    worry_step: str | None = None  # how the worry step ended; None if it never ran


@dataclass
class ReviewAssistant:
    path: Path
    submission_id: str
    checks: list[dict] | None = None  # the fixed checks' findings; None = the plain ones below
    today: str = TODAY
    photo_notes: Callable[[str], list[dict]] | None = None
    second_look: Callable[[str, str], dict] | None = None  # (photo id, reason): one a claim
    view: ReviewView = field(init=False)
    seen: set[str] = field(init=False, default_factory=set)
    opened: list[dict] = field(init=False, default_factory=list)
    second_looks: int = field(init=False, default=0)

    def __post_init__(self) -> None:
        self.view = ReviewView(self.path, self.submission_id, today=self.today)
        conn = open_read_only(self.path)
        try:
            row = conn.execute(
                "SELECT location, summary, coverage_snapshot_json FROM claims"
                " WHERE claim_number = ?",
                (self.view.claim_number,),
            ).fetchone()
        finally:
            conn.close()
        self.part, self.reported = row["location"], row["summary"]
        self._snapshot = row["coverage_snapshot_json"]

    # -- tools

    def open_checks(self) -> list[dict]:
        if self.checks is not None:
            return [{k: self.view.redactor.safe(str(v)) for k, v in c.items()} for c in self.checks]
        found = []
        for paper in self.view.file_papers():
            if paper["kind"] in MONEY_KINDS and paper["dated"] < self.view.loss_date:
                found.append(
                    {
                        "rule": "paper dated before the storm",
                        "source": paper["id"],
                        "text": f"{paper['kind']} {paper['id']} is dated {paper['dated']},"
                        f" before the loss on {self.view.loss_date}.",
                    }
                )
        money = [p for p in self.view.file_papers() if p["kind"] in MONEY_KINDS]
        if len(money) >= 2:
            found.append(
                {
                    "rule": "more than one estimate or invoice",
                    "source": ", ".join(p["id"] for p in money),
                    "text": f"{len(money)} estimates or invoices on file; check they agree.",
                }
            )
        past = self.view.past_claims()
        same_storm = [c for c in past if c["date"] == self.view.loss_date]
        older = [c for c in past if c["date"] < self.view.loss_date]
        if same_storm:
            found.append(
                {
                    "rule": "another report of this storm on this home",
                    "source": ", ".join(c["claim"] for c in same_storm),
                    "text": "Another claim on this policy has the same loss date.",
                }
            )
        if older:
            found.append(
                {
                    "rule": "older claims on this home",
                    "source": "past_claims",
                    "text": f"{len(older)} older claim(s) on this policy; see past_claims.",
                }
            )
        return found

    def file_papers(self) -> list[dict]:
        papers = self.view.file_papers()
        self.seen.update(p["id"] for p in papers)
        return papers

    def read_papers(self, ids: list[str]) -> list[dict]:
        out = self.view.read_papers(ids)
        self.seen.update(p["id"] for p in out if "error" not in p)
        return out

    def photo_notes_tool(
        self, second_look_of: str | None = None, reason: str | None = None
    ) -> list[dict] | dict:
        if second_look_of:
            if self.second_look is None:
                raise ToolRefused("No second look is available; say the photo needs a person.")
            if not (reason or "").strip():
                raise ToolRefused("Say why the second look is needed, in reason.")
            if self.second_looks >= 1:
                raise ToolRefused("One second look per claim. Say what's still unclear.")
            self.second_looks += 1
            return self.second_look(second_look_of, self.view.redactor.safe(reason.strip()))
        if self.photo_notes is not None:
            return self.photo_notes(self.submission_id)
        return [
            {"id": p["id"], "look": "no saved photo look; a written photo record is a paper"}
            for p in self.view.file_papers()
            if p["kind"] == "photo"
        ]

    def policy_on_loss_date(self) -> dict:
        self.seen.add("policy")
        try:
            view = coverage_view(json.loads(self._snapshot))
        except (UnknownCoverageShape, ValueError, TypeError):
            coverage: dict = {"readable": False}
        else:

            def line(item) -> dict:
                if item.amount_usd is None:
                    return {"line": item.label, "amount_usd": None, "migrated": False}
                return {"line": item.label, "amount_usd": item.amount_usd}

            coverage = {
                "limits": [line(x) for x in view.lines],
                "deductibles": [line(x) for x in view.deductibles],
            }
            note = required_coverage_note(json.loads(self._snapshot))
            if note:
                coverage["say_exactly"] = note
        return {
            "as_frozen_when_the_claim_opened": coverage,
            "wording": self._wording(),
            "cite": 'Cite "policy" for the limits, or a section\'s source for its wording.',
        }

    def _wording(self) -> list[dict] | str:
        """The wording sections that matter, each with its own source key to cite, like
        "policy:Section I: Exclusions"."""
        year = self.view.loss_date[:4]
        number = self.view.policy_number.removeprefix("JVM-")
        doc = POLICY_DOCS / f"JVM-DOC-{number}-{year}.md"
        if not doc.exists():
            return "No policy wording on file for this policy and year."
        try:
            text = redact_policy_document(doc.read_text(encoding="utf-8"))
        except RedactionError:
            return (
                "The policy wording couldn't be cleaned, so it isn't shown; the adjuster reads it."
            )
        sections = []
        for chunk in re.split(r"\n(?=### )", text):
            heading = chunk.splitlines()[0] if chunk else ""
            if heading.startswith("### ") and any(s in heading for s in WORDING_SECTIONS):
                source = "policy:" + self.view.redactor.safe(heading[4:].strip())
                body = self.view.redactor.safe("\n".join(chunk.splitlines()[1:]).strip())
                sections.append({"source": source, "text": body})
                self.seen.add(source)
        return sections or "No wording sections found."

    def past_claims(self) -> list[dict]:
        return self.view.past_claims()

    def open_past_claim(self, claim: str, reason: str) -> dict:
        if any(o["claim"] == claim for o in self.opened):
            raise ToolRefused("Already opened; use what it returned.")
        hit = NOT_ALLOWED_WORDS.search(reason or "") or DECISION_WORDS.search(reason or "")
        if hit:
            # The reason goes on the adjuster's page with the note, so it meets the same rule.
            raise ToolRefused(
                f"Give the reason without the word '{hit.group(0)}'. {WORDS_TO_AVOID}"
            )
        out = self.view.open_past_claim(claim, reason)
        self.opened.append({"claim": claim, "reason": out["reason"]})
        self.seen.add(claim)
        self.seen.update(p["id"] for p in out["papers"])
        return out

    def repair_records(self) -> list[dict]:
        records = self.view.repair_records()
        self.seen.update(r["work"] for r in records)
        return records

    def write_note(
        self,
        points: list[dict],
        worries: list[dict] | None = None,
        not_known: list[str] | None = None,
        flag: object = None,  # ignored if the model sends one: code sets the flag
    ) -> dict:
        if not points:
            raise ToolRefused(
                "Give at least one point: what you wondered about and what you found."
            )
        clean_points = []
        if not isinstance(points, list):
            raise ToolRefused("points is a list of objects, each with text and sources.")
        for point in points:
            if not isinstance(point, dict):
                raise ToolRefused("Each point is an object with text and sources.")
            text = str(point.get("text", "")).strip()
            sources = [str(s) for s in point.get("sources") or []]
            if not text or not sources:
                raise ToolRefused("Every point needs text and at least one source.")
            unseen = [s for s in sources if s not in self.seen]
            if unseen:
                raise ToolRefused(
                    "A point names a source you haven't opened. Use ids you were shown."
                )
            clean_points.append({"text": text, "sources": sources})
        unknown = [str(u).strip() for u in (not_known or []) if str(u).strip()]
        clean_worries = self._check_worries(worries)
        words = " ".join(
            [p["text"] for p in clean_points]
            + unknown
            + [w["worry"] + " " + w["how_cleared"] for w in clean_worries]
        )
        hit = NOT_ALLOWED_WORDS.search(words) or DECISION_WORDS.search(words)
        if hit:
            raise ToolRefused(
                f"Rewrite without the word '{hit.group(0)}'. {WORDS_TO_AVOID} State what"
                " matches and what doesn't."
            )
        for p in clean_points:
            p["text"] = self.view.redactor.safe(p["text"])
        unknown = [self.view.redactor.safe(u) for u in unknown]
        for w in clean_worries:
            w["worry"] = self.view.redactor.safe(w["worry"])
            w["how_cleared"] = self.view.redactor.safe(w["how_cleared"])
            if not w["shown_by"] and not w["cleared_by"]:
                unknown.append(w["worry"])  # nothing shows it either way: a question, not a flag
        return {
            "flag": flag_from(clean_worries),
            "points": clean_points,
            "worries": clean_worries,
            "not_known": unknown,
        }

    def _check_worries(self, worries: object, allowed: set[str] | None = None) -> list[dict]:
        if worries is None:
            return []
        if not isinstance(worries, list):
            raise ToolRefused("worries is a list of objects (worry, kind, shown_by, cleared_by).")
        clean = []
        for w in worries:
            if not isinstance(w, dict):
                raise ToolRefused("Each worry is an object: worry, kind, shown_by, cleared_by.")
            text = str(w.get("worry", "")).strip()
            kind = str(w.get("kind", "")).strip()
            if not text:
                raise ToolRefused("Each worry says in a few words what you wondered about.")
            if kind not in WORRY_KINDS:
                raise ToolRefused(f"A worry's kind is one of: {'; '.join(WORRY_KINDS)}.")
            shown = _sources(w.get("shown_by"))
            cleared = _sources(w.get("cleared_by"))
            how = str(w.get("how_cleared") or "").strip()
            known = self.seen if allowed is None else allowed
            if any(s not in known for s in shown + cleared):
                raise ToolRefused(
                    "A worry names a source you haven't opened. Use ids you were shown."
                )
            both = sorted(set(shown) & set(cleared))
            if both:
                raise ToolRefused(
                    f"{', '.join(both)} can't both show a worry and clear it. A paper that shows"
                    " the mismatch goes in shown_by only."
                )
            if cleared and not how:
                raise ToolRefused("Say in how_cleared what the clearing sources show.")
            if how and not cleared:
                raise ToolRefused("Name the sources that clear it in cleared_by.")
            clean.append(
                {
                    "worry": text,
                    "kind": kind,
                    "shown_by": shown,
                    "cleared_by": cleared,
                    "how_cleared": how,
                }
            )
        return clean

    def tools(self) -> list[ToolSpec]:
        empty = {"type": "object", "properties": {}}
        ids = {"type": "array", "items": {"type": "string"}, "maxItems": 5}
        return [
            ToolSpec(
                "open_checks",
                "The fixed checks' open questions on this claim, each with its rule and source.",
                empty,
                self.open_checks,
            ),
            ToolSpec(
                "file_papers",
                "All of this claim's papers: id, kind, title, who sent it, dates.",
                empty,
                self.file_papers,
            ),
            ToolSpec(
                "read_papers",
                "The text of up to five papers at once, by id. Personal details are taken out.",
                {"type": "object", "properties": {"ids": ids}, "required": ["ids"]},
                self.read_papers,
            ),
            ToolSpec(
                "photo_notes",
                "Saved photo looks. Give second_look_of a photo id, and reason, for one stronger"
                " look, only when the first look was unsure or the photo and papers disagree.",
                {
                    "type": "object",
                    "properties": {
                        "second_look_of": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                },
                self.photo_notes_tool,
            ),
            ToolSpec(
                "policy_on_loss_date",
                "Limits and deductibles frozen when the claim opened, and the policy wording"
                " (perils, exclusions, conditions) for the loss year.",
                empty,
                self.policy_on_loss_date,
            ),
            ToolSpec(
                "past_claims",
                "Older claims on this policy, and other reports of this storm on it: number, date,"
                " cause, part. No outcome or amount.",
                empty,
                self.past_claims,
            ),
            ToolSpec(
                "open_past_claim",
                "One older claim's papers. Give the reason first; it is kept with the look-up.",
                {
                    "type": "object",
                    "properties": {"reason": {"type": "string"}, "claim": {"type": "string"}},
                    "required": ["reason", "claim"],
                },
                self.open_past_claim,
            ),
            ToolSpec(
                "repair_records",
                "Work records on this home: id, date, kind of work, who did it.",
                empty,
                self.repair_records,
            ),
            ToolSpec(
                "write_note",
                "End with the adjuster's note: points (text and sources), each worry you"
                " followed up with what shows it and what clears it, and not_known.",
                {
                    "type": "object",
                    "properties": {
                        "worries": _WORRY_SCHEMA,
                        "points": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "text": {"type": "string"},
                                    "sources": {"type": "array", "items": {"type": "string"}},
                                },
                                "required": ["text", "sources"],
                            },
                        },
                        "not_known": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["points", "worries"],
                },
                self.write_note,
                final=True,
            ),
        ]

    def opening(self) -> str:
        return (
            f"Storm report {self.submission_id}, storm on {STORM_DATE}. Loss date"
            f" {self.view.loss_date}. Today is {self.today}.\n"
            f"Reported part: {self.view.redactor.safe(self.part)}.\n"
            f"What was reported: {self.view.redactor.safe(self.reported)}"
        )

    def run(self, model: AssistantModel | None, **limits) -> ReviewNote:
        result = assistant_loop.run_assistant(
            model, SYSTEM_PROMPT, self.opening(), self.tools(), **limits
        )
        if result.finished and result.outcome:
            out = result.outcome
            out, worry_stop = self._worry_step(
                model, out, limits.get("on_call"), limits.get("claim_budget")
            )
            restore = self.view.redactor.restore
            points = [{"text": restore(p["text"]), "sources": p["sources"]} for p in out["points"]]
            worries = [
                {**w, "worry": restore(w["worry"]), "how_cleared": restore(w["how_cleared"])}
                for w in out["worries"]
            ]
            return ReviewNote(
                self.submission_id,
                out["flag"],
                points,
                [restore(u) for u in out["not_known"]],
                worries,
                self.opened,
                run=result,
                worry_step=worry_stop,
            )
        return ReviewNote(
            self.submission_id,
            False,
            [],
            [f"The review assistant stopped: {result.stop}. The adjuster reviews this file."],
            [],
            self.opened,
            stopped=result.stop,
            run=result,
        )

    def _worry_step(self, model, out: dict, on_call, claim_budget=None) -> tuple[dict, str]:
        """List the worries from the finished note alone, in a fresh context (30 Dec).

        The note's text is already cleaned of personal details. The step sees nothing else: no
        papers, no tools to open anything. Its list replaces the note's own; the flag is then
        worked out again in code. If it stops, the note's own worries and flag stand.
        """
        allowed = {s for p in out["points"] for s in p["sources"]}  # only what the note cites
        mismatch = {s for p in out["points"] if says_mismatch(p["text"]) for s in p["sources"]}
        pushed_back = False

        def list_worries(worries: list[dict] | None = None) -> dict:
            nonlocal pushed_back
            clean = self._check_worries(worries or [], allowed)
            doubtful = sorted({s for w in clean for s in w["cleared_by"] if s in mismatch})
            if doubtful and not pushed_back:
                pushed_back = True
                raise ToolRefused(
                    f"In cleared_by you name {', '.join(doubtful)}, which the note cites where it"
                    " says something doesn't match. A paper that shows the mismatch goes in"
                    " shown_by, not cleared_by. If it really explains why it's fine, send the"
                    " same list again."
                )
            words = " ".join(w["worry"] + " " + w["how_cleared"] for w in clean)
            hit = NOT_ALLOWED_WORDS.search(words) or DECISION_WORDS.search(words)
            if hit:
                raise ToolRefused(f"Rewrite without the word '{hit.group(0)}'. {WORDS_TO_AVOID}")
            for w in clean:
                w["worry"] = self.view.redactor.safe(w["worry"])
                w["how_cleared"] = self.view.redactor.safe(w["how_cleared"])
            return {"worries": clean}

        tool = ToolSpec(
            "list_worries",
            "List each worry the note followed up, with what shows it and what clears it.",
            {
                "type": "object",
                "properties": {"worries": _WORRY_SCHEMA},
                "required": ["worries"],
            },
            list_worries,
            final=True,
        )
        opening = json.dumps(
            {
                "points": out["points"],
                "not_known": out["not_known"],
                "older_claims_opened": sorted({o["claim"] for o in self.opened} & allowed),
            },
            ensure_ascii=False,
        )
        step = assistant_loop.run_assistant(
            model,
            WORRY_PROMPT,
            opening,
            [tool],
            max_lookups=0,
            token_budget=WORRY_TOKEN_BUDGET,
            on_call=on_call,
            claim_budget=claim_budget,
        )
        if not (step.finished and step.outcome):
            line = (
                f"The list of worries couldn't be made ({step.stop}), so the flag rests on the"
                " note alone. Read the points above for what doesn't match."
            )
            return {**out, "not_known": [*out["not_known"], line]}, step.stop
        worries = step.outcome["worries"]
        unknown = list(out["not_known"])
        unknown += [w["worry"] for w in worries if not w["shown_by"] and not w["cleared_by"]]
        merged = {**out, "worries": worries, "flag": flag_from(worries), "not_known": unknown}
        return merged, step.stop


def _sources(value: object) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        raise ToolRefused("shown_by and cleared_by are lists of source ids.")
    return [str(v).strip() for v in value if str(v).strip()]


def flag_from(worries: list[dict]) -> bool:
    """The flag, worked out in code: a worry that matters, shown by a source, not cleared."""
    return any(w["kind"] in FLAG_KINDS and w["shown_by"] and not w["cleared_by"] for w in worries)


_WORRY_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "worry": {"type": "string"},
            "kind": {"type": "string", "enum": list(WORRY_KINDS)},
            "shown_by": {"type": "array", "items": {"type": "string"}},
            "cleared_by": {"type": "array", "items": {"type": "string"}},
            "how_cleared": {"type": "string"},
        },
        "required": ["worry", "kind", "shown_by", "cleared_by"],
    },
}
