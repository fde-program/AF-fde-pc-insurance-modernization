"""Run every evidence-note test question against today's word search and the new search.

    uv run python -m scripts.evaluate_evidence_search

Builds a throwaway database (the start-up data plus the five made-up storm claims) in a
temporary folder, so the desk's own database is never touched. No network is used.

Pass rule (T4): the expected note comes first with a score strictly higher than every other
note (a tie fails), and no note the question should avoid comes back.
"""

from __future__ import annotations

import json
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app.config import PROJECT_ROOT
from app.modernization.contracts import EvidenceRetriever, RetrievalHit
from app.modernization.evidence_search import ConceptEvidenceRetriever
from app.modernization.local_baseline import KeywordEvidenceRetriever
from app.modernization.storm_claims import add_storm_claims
from app.repositories import Repositories
from app.seed import seed_database

CASE_FILES = (
    PROJECT_ROOT / "training" / "evaluation" / "rag_cases.json",
    PROJECT_ROOT / "training" / "evaluation" / "storm_evidence_cases.json",
)
LIMIT = 5  # the claim page asks for five notes


@dataclass(frozen=True, slots=True)
class Outcome:
    case_id: str
    passed: bool
    reason: str
    top: str | None


def load_cases(paths: tuple[Path, ...] = CASE_FILES) -> list[dict]:
    cases: list[dict] = []
    for path in paths:
        cases.extend(json.loads(path.read_text())["cases"])
    return cases


def judge(case: dict, hits: list[RetrievalHit]) -> Outcome:
    """Apply the T4 pass rule to one question's results."""
    expected = case["expected_evidence"][0]
    avoided = [h.evidence_number for h in hits if h.evidence_number in case["must_not_return"]]
    top = hits[0].evidence_number if hits else None
    if not hits:
        return Outcome(case["id"], False, "nothing found", None)
    if top != expected:
        return Outcome(case["id"], False, f"{top} came first, not {expected}", top)
    if len(hits) > 1 and hits[1].score >= hits[0].score:
        return Outcome(case["id"], False, f"tie with {hits[1].evidence_number}", top)
    if avoided:
        return Outcome(case["id"], False, "returned a note to avoid: " + ", ".join(avoided), top)
    return Outcome(case["id"], True, "right note first, strictly ahead", top)


def evaluate(retriever: EvidenceRetriever, cases: list[dict]) -> list[Outcome]:
    return [
        judge(case, retriever.search(case["claim_number"], case["question"], limit=LIMIT))
        for case in cases
    ]


def build_database(folder: Path) -> Repositories:
    path = folder / "evidence-search-eval.db"
    seed_database(path, force=True)
    add_storm_claims(path)
    return Repositories(path)


def run(cases: list[dict] | None = None) -> dict[str, list[Outcome]]:
    cases = cases if cases is not None else load_cases()
    with tempfile.TemporaryDirectory() as folder:
        repositories = build_database(Path(folder))
        return {
            "word search (today)": evaluate(KeywordEvidenceRetriever(repositories), cases),
            "new search": evaluate(ConceptEvidenceRetriever(repositories), cases),
        }


def report(results: dict[str, list[Outcome]], cases: list[dict]) -> str:
    lines: list[str] = []
    questions = {case["id"]: case["question"] for case in cases}
    for name, outcomes in results.items():
        passed = sum(o.passed for o in outcomes)
        lines.append(f"== {name}: {passed} of {len(outcomes)} passed")
        for outcome in outcomes:
            mark = "PASS" if outcome.passed else "FAIL"
            lines.append(
                f"{mark}  {outcome.case_id:9} {questions[outcome.case_id]}  ({outcome.reason})"
            )
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    cases = load_cases()
    results = run(cases)
    print(report(results, cases))
    return 0


if __name__ == "__main__":
    sys.exit(main())
