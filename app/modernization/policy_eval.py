"""T12: prove the policy search finds the right thing, misses included.

Runs the question set in training/evaluation/policy_search_cases.json against one search mode
and gives a row per question: what came back, the right answer, hit or miss. A run with any
passage from the wrong policy, or the wrong version of the right policy, fails outright.

Hit rules:
- a wording case is a hit when the search is confident (not "no clear match") and one of the
  top 5 passages is from the right document and touches one of the right sections;
- "unknown" / "no_document" cases are hits when the search gives that status and no passage;
- "nothing" cases are hits only when no passage comes back at all (Tomás, 15 December);
- the 250902 case is a hit when its limits are never shown and the client's sentence is.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.modernization.evidence_prompt import required_coverage_note
from app.modernization.policy_library import document_in_force
from app.modernization.policy_search import LIMIT_SECTIONS, OK, PolicySearch, words
from app.seed import CLAIMS, POLICIES

CASES = Path(__file__).resolve().parents[2] / "training/evaluation/policy_search_cases.json"
# Dana, 17 Dec: caller-style questions written before any run, never used to pick a setting
HELDOUT = CASES.with_name("policy_search_heldout_cases.json")


@dataclass(slots=True)
class EvalRow:
    case_id: str
    question: str
    expected: str
    got: str
    hit: bool
    wrong_policy: bool
    context_recall: float | None = None  # share of the reference's key facts in the top 5
    context_precision: float | None = None  # Ragas: mean precision@k at each relevant rank
    pollution: float | None = None  # share of the top 5 that is not a right section


def load_cases(path: Path = CASES) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def _claim_context(claim_number: str) -> tuple[str, date, dict | None]:
    claim = next(c for c in CLAIMS if c["claim_number"] == claim_number)
    snapshot = claim["snapshot"]
    if snapshot is None:  # new claims freeze the policy's coverage at first notice
        policy = next(p for p in POLICIES if p[0] == claim["policy"])
        snapshot = policy[6]
    return claim["policy"], date.fromisoformat(claim["incident_date"]), snapshot


def run_case(search: PolicySearch, case: dict, mode: str) -> EvalRow:
    if "claim" in case:
        policy, loss, snapshot = _claim_context(case["claim"])
    else:
        policy, loss, snapshot = case["policy"], date.fromisoformat(case["loss_date"]), None
    note = required_coverage_note(snapshot) if snapshot else None
    missing = bool(note)  # some limit never came over: never show limits
    result = search.search(
        policy,
        loss,
        case["question"],
        mode=mode,
        withhold_sections=LIMIT_SECTIONS if missing else (),
        note=note or "",
    )
    documents = search.library.get(policy, [])
    in_force = document_in_force(documents, loss)
    wrong = any(in_force is None or hit.document_id != in_force.document_id for hit in result.hits)
    got = result.status + (
        f": {result.hits[0].document_id} / {result.hits[0].section}" if result.hits else ""
    )
    recall = precision = pollution = None
    if "sections" in case:
        relevant = [
            h.document_id == case["document"] and bool(set(case["sections"]) & set(h.sections))
            for h in result.hits
        ]
        precision = context_precision(relevant)
        pollution = (1 - sum(relevant) / len(relevant)) if relevant else None
        if case.get("claims"):
            context = " ".join(h.text for h in result.hits).lower()
            recall = sum(c.lower() in context for c in case["claims"]) / len(case["claims"])
        expected = f"{case['document']} / {' or '.join(case['sections'])}"
        hit = result.status == OK and any(
            h.document_id == case["document"] and set(case["sections"]) & set(h.sections)
            for h in result.hits
        )
    elif "withheld_sections" in case:
        expected = "limits never shown; client's sentence"
        hit = case["note_includes"] in result.note and not any(
            set(case["withheld_sections"]) & set(h.sections) for h in result.hits
        )
    elif case["status"] == "nothing":
        expected = "no passage"
        hit = not result.hits
    else:
        expected = f"{case['status']}, no passage"
        hit = result.status == case["status"] and not result.hits
    hit = hit and not wrong  # Charles, 18 Dec: a wrong-policy passage fails the run outright
    return EvalRow(
        case["id"], case["question"], expected, got, hit, wrong, recall, precision, pollution
    )


def run(search: PolicySearch, mode: str, cases: list[dict] | None = None) -> list[EvalRow]:
    rows = [run_case(search, case, mode) for case in cases or load_cases()]
    return sorted(rows, key=lambda r: (r.hit, r.case_id))  # misses first


def recall_at_5(rows: list[EvalRow]) -> float:
    return sum(r.hit for r in rows) / len(rows) if rows else 0.0


def context_precision(relevant: list[bool]) -> float:
    """Ragas context precision: mean of precision@k at every rank k holding a relevant chunk."""
    scores, found = [], 0
    for k, is_relevant in enumerate(relevant, start=1):
        if is_relevant:
            found += 1
            scores.append(found / k)
    return sum(scores) / len(scores) if scores else 0.0


def mean(values: list[float | None]) -> float | None:
    kept = [v for v in values if v is not None]
    return sum(kept) / len(kept) if kept else None


def scorecard(rows: list[EvalRow]) -> dict[str, float | None]:
    """Retrieval scores, reported apart from any generation scores (Day 9)."""
    return {
        "recall@5": recall_at_5(rows),
        "context_recall": mean([r.context_recall for r in rows]),
        "context_precision": mean([r.context_precision for r in rows]),
        "pollution": mean([r.pollution for r in rows]),
        "wrong_policy_runs": float(sum(r.wrong_policy for r in rows)),
    }


# ---- Generation side: ready for when the desk writes answers (not in T10's scope) ----------
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def faithfulness(answer: str, contexts: list[str], support: float = 0.8) -> float:
    """Share of the answer's sentences grounded in the retrieved passages.

    A deterministic stand-in for an LLM judge: a sentence counts as supported when at least
    `support` of its content words, and every number in it, appear in the passages.
    """
    context_words = set(words(" ".join(contexts)))
    context_text = " ".join(contexts)
    sentences = [x for x in _SENTENCE.split(answer.strip()) if words(x)]
    if not sentences:
        return 0.0
    supported = 0
    for sentence in sentences:
        said = set(words(sentence))
        numbers = re.findall(r"\$?\d[\d,]*", sentence)
        if len(said & context_words) / len(said) >= support and all(
            n in context_text for n in numbers
        ):
            supported += 1
    return supported / len(sentences)


def answer_relevance(answer: str, case: dict) -> float:
    """Share of the reference answer's key facts that the answer actually states."""
    claims = case.get("claims") or []
    if not claims:
        return 0.0
    return sum(c.lower() in answer.lower() for c in claims) / len(claims)
