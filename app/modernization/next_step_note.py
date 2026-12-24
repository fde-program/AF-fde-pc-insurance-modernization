"""Draft the next-step note for the adjuster (ticket T15).

The facts come only from T14's ``GapCheck``. The model may reword them into a short note, but
code checks the draft before anyone sees it, the code-owned checklist is always shown under
it, and a plain template note with the same facts is always ready as the fallback. The
adjuster edits or discards the draft: nothing here saves, sends or changes anything.

Only the claim number, its status and the missing-item messages are sent to the model: never
policyholder details, the claim narrative, evidence text or a legacy case reference.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

from app.modernization.claim_summary import (
    REASON_DOWN,
    ModelUnavailable,
    SummaryModel,
    unavailable_reason,
)
from app.modernization.evidence_prompt import AS400_REF, DECISION_WORDS, EMAIL, PHONE
from app.modernization.missing_item import GapCheck

PROMPT_VERSION = "next-step-note/v2"
MAX_NOTE_CHARS = 700

NEXT_STEPS = {
    "no_evidence": "Request the first evidence for this claim.",
    "evidence_not_verified": "Ask an evidence reviewer to verify the waiting records.",
    "needs_verified_evidence": "Collect and verify more evidence before a decision review.",
    "limit_not_migrated": (
        "Look up the original amount in the old records, or send a request to underwriting."
    ),
    "coverage_unreadable": "Check the coverage on the paper policy.",
    "status_unknown": "Check the claim status by hand.",
    "evidence_status_unknown": "Check the evidence records by hand.",
    "deductible_not_migrated": (
        "Look up the original amount in the old records, or send a request to underwriting."
    ),
}
DECIDED_NOTE = "This claim is already decided. No next step is suggested."
NOTHING_MISSING_NOTE = "Nothing is missing. The claim is ready for a decision review."

SYSTEM = (
    "You reword a checklist into a short, plain note for an insurance claims adjuster. "
    "Start the note with 'Claim <number>:' using the claim number given. "
    "Use only the facts given. Do not add facts, numbers, names or advice. "
    "Never say whether a claim should be approved, denied, paid or covered. "
    "Keep every sentence that starts with 'KEEP:' exactly as written, without the prefix. "
    "Reply with the note text only, at most 5 short lines."
)

# Legacy systems by name, and the shapes of names and addresses. The model is never sent any
# of these, so a draft that has one made it up.
LEGACY_WORD = re.compile(r"\bAS\s*/?\s*400\b|\bPolaris\b", re.IGNORECASE)
PERSON_OR_PLACE = re.compile(
    r"\b(Mr|Mrs|Ms|Dr)\.?\s+[A-Z]|\b(street|st|avenue|ave|road|rd|lane|ln|drive|dr|blvd)\b\.?"
    r"\s*(,|$)|\bpolicyholder'?s? (name|address)\b",
    re.IGNORECASE | re.MULTILINE,
)

# Grounding: every word in the AI wording must come from the facts we sent, or be one of these
# plain joining words. A word that is neither (an "arson", a "confirms", an "all") is a fact
# the model added, so the draft is held back. No negations or "all/every" words are listed
# here: they can only be used where the facts already use them.
JOINING_WORDS = frozenset(
    "a an the this that these those it its they them their there is are was be has have "
    "to of for in on at by with from as and or but so then also still yet now currently "
    "please ask can could should will would may one two three four five first next step steps "
    "claim claims note".split()
)
# "has been verified", "is complete" and the like say a step is already done. A sentence like
# that is only shown if it is one of the fact sentences word for word (the facts' own "No
# usable evidence has been added yet.").
DONE_CLAIM = re.compile(
    r"\b(has|have|had|is|are|was|were)\s+(now\s+)?(been\s+)?(fully\s+)?"
    r"(verified|added|reviewed|confirmed|completed?|done|finished|received|resolved|ready)\b",
    re.IGNORECASE,
)
# A "no", "not" or "never" can flip a fact into its opposite, so it gets the same rule.
NEGATION = re.compile(r"\b(no|not|never|none|nothing|without|cannot)\b|n't\b", re.IGNORECASE)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")


def _stem(word: str) -> str:
    word = word.lower().strip("'")
    for suffix, keep in (
        ("ied", "y"),
        ("ies", "y"),
        ("ing", ""),
        ("ed", ""),
        ("es", ""),
        ("s", ""),
    ):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)] + keep
    return word


def _words(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[A-Za-z][A-Za-z']*", text)}


def _fact_text(check: GapCheck) -> str:
    return build_request(check)["messages"][0]["content"][0]["text"] + "\n" + checklist(check)


def unsupported_words(text: str, check: GapCheck) -> set[str]:
    """Words in the draft that neither the facts nor the joining words account for."""
    text = text.replace(check.claim_number, " ")
    allowed = _words(_fact_text(check)) | {_stem(w) for w in JOINING_WORDS}
    return _words(text) - allowed


def _sentences(text: str) -> list[str]:
    return [" ".join(x.lower().split()) for x in SENTENCE_END.split(text) if x.strip()]


def says_done_when_not(text: str, check: GapCheck) -> bool:
    facts = set(_sentences(_fact_text(check).replace("KEEP: ", "").replace("- ", "")))
    # the "Claim <number>:" lead-in is ours, not part of the sentence
    lead_in = re.compile(rf"(\bclaim\s+)?{re.escape(check.claim_number)}\s*:\s*", re.IGNORECASE)
    said = _sentences(lead_in.sub("", text))
    return any((DONE_CLAIM.search(x) or NEGATION.search(x)) and x not in facts for x in said)


# Reasons shown to the adjuster when the note is the plain template (see T19).
REASON_OFF = "AI wording is switched off"
REASON_HELD_BACK = "the AI wording didn't pass our checks"


@dataclass(frozen=True, slots=True)
class NoteDraft:
    text: str
    source: str  # "ai" | "template" | "none"
    reason: str = ""  # why it's the template, empty when the AI wording was used
    cost_usd: float = 0.0


def _steps(check: GapCheck) -> list[str]:
    seen: list[str] = []
    for item in check.items:
        step = NEXT_STEPS.get(item.code)
        if step and step not in seen:
            seen.append(step)
    return seen


def checklist(check: GapCheck) -> str:
    """The code-owned facts: every missing item and next step, always shown in full."""
    status = check.status.replace("_", " ").lower()
    lines = [f"Claim {check.claim_number} ({status}): still missing"]
    lines += [f"- {item.message}" for item in check.items]
    lines += ["Next step:"] + [f"- {step}" for step in _steps(check)]
    return "\n".join(lines)


def template_note(check: GapCheck) -> str:
    if check.decided:
        return DECIDED_NOTE
    if check.nothing_missing:
        return NOTHING_MISSING_NOTE
    return checklist(check)


def build_request(check: GapCheck) -> dict:
    facts = [f"Claim {check.claim_number}, status {check.status}."]
    for item in check.items:
        prefix = "KEEP: " if "never came over" in item.message else ""
        facts.append(prefix + item.message)
    facts += [f"Next step: {step}" for step in _steps(check)]
    return {
        "prompt_version": PROMPT_VERSION,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": [{"text": "\n".join(facts)}]}],
        "_claim": {"claim_number": check.claim_number},
    }


def _allowed_numbers(check: GapCheck) -> set[str]:
    return set(re.findall(r"\d+", " ".join(i.message for i in check.items)))


def has_claim_number(text: str, claim_number: str) -> bool:
    """The exact claim number as its own token, not inside a longer id."""
    return re.search(rf"(?<![\w-]){re.escape(claim_number)}(?![\w-])", text) is not None


def check_note(text: str, check: GapCheck) -> list[str]:
    """Problems with a model draft; an empty list means it can be shown."""
    problems = []
    if not text.strip():
        problems.append("empty")
    # the "Claim <number>: " prefix we may add doesn't count against the model's length limit
    if len(text.removeprefix(f"Claim {check.claim_number}: ")) > MAX_NOTE_CHARS:
        problems.append("too long")
    if DECISION_WORDS.search(text):
        problems.append("decision wording")
    if not has_claim_number(text, check.claim_number):
        problems.append("claim number missing")
    if (
        AS400_REF.search(text)
        or LEGACY_WORD.search(text)
        or PHONE.search(text)
        or EMAIL.search(text)
        or PERSON_OR_PLACE.search(text)
    ):
        problems.append("private detail")
    # The full claim number may appear; any other number must come from the facts.
    numbers = set(re.findall(r"\d+", text.replace(check.claim_number, " ")))
    if "$" in text or numbers - _allowed_numbers(check):
        problems.append("number not in the facts")
    # Facts only (T15): nothing the facts don't say, and never "done" for a step still open.
    if unsupported_words(text, check) or says_done_when_not(text, check):
        problems.append("not in the facts")
    for item in check.items:
        if "never came over" in item.message and item.message not in text:
            problems.append("client wording changed")
    return problems


def draft_note(
    check: GapCheck, model: SummaryModel | None, timeout_seconds: float = 10.0
) -> NoteDraft:
    """The model's wording if it passes every check, else the template note with a reason."""
    if check.decided or check.nothing_missing:
        return NoteDraft(template_note(check), "none")
    if model is None:
        return NoteDraft(template_note(check), "template", REASON_OFF)
    try:
        reply = model.complete(build_request(check), deadline=time.monotonic() + timeout_seconds)
    except ModelUnavailable as exc:
        return NoteDraft(template_note(check), "template", unavailable_reason(exc), exc.cost_usd)
    except Exception:  # any other failure still leaves the adjuster a complete note
        return NoteDraft(template_note(check), "template", REASON_DOWN)
    text = reply.text.strip()
    if text and not has_claim_number(text, check.claim_number):
        # The number is ours, not the model's: add it rather than throw away a good paraphrase.
        text = f"Claim {check.claim_number}: {text}"
    if reply.stop_reason != "end_turn" or check_note(text, check):
        return NoteDraft(template_note(check), "template", REASON_HELD_BACK, reply.cost_usd)
    # The AI wording leads, and the full checklist always follows, so no gap can be dropped.
    return NoteDraft(f"{text}\n\n{checklist(check)}", "ai", "", reply.cost_usd)
