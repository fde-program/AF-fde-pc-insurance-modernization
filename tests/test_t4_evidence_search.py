"""T4: local evidence-note search, the pass rule and the one evaluation command."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from app.modernization.contracts import RetrievalHit
from app.modernization.evidence_search import (
    ConceptEvidenceRetriever,
    score_notes,
    stem,
    tokens,
)
from app.modernization.local_baseline import KeywordEvidenceRetriever
from app.modernization.storm_claims import add_storm_claims
from scripts import evaluate_evidence_search as evaluation
from tests.conftest import choose_role

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL = ROOT / "training" / "evaluation" / "rag_cases.json"
STORM = ROOT / "training" / "evaluation" / "storm_evidence_cases.json"


def _hit(number: str, score: float) -> RetrievalHit:
    return RetrievalHit(evidence_number=number, title="t", excerpt="e", score=score)


CASE = {"id": "x", "expected_evidence": ["A"], "must_not_return": ["C"]}


def test_pass_rule_needs_the_right_note_strictly_first_and_no_avoided_note():
    assert evaluation.judge(CASE, [_hit("A", 0.9), _hit("B", 0.2)]).passed
    assert evaluation.judge(CASE, [_hit("A", 0.9)]).passed
    tie = evaluation.judge(CASE, [_hit("A", 0.5), _hit("B", 0.5)])
    assert not tie.passed and "tie" in tie.reason
    assert not evaluation.judge(CASE, [_hit("B", 0.9), _hit("A", 0.2)]).passed
    avoided = evaluation.judge(CASE, [_hit("A", 0.9), _hit("C", 0.1)])
    assert not avoided.passed and "avoid" in avoided.reason
    assert not evaluation.judge(CASE, []).passed


def test_question_sets_have_the_three_originals_and_at_least_five_storm_questions():
    original = evaluation.load_cases((ORIGINAL,))
    storm = evaluation.load_cases((STORM,))
    assert [c["id"] for c in original] == ["rag-001", "rag-002", "rag-003"]
    assert len(storm) >= 5
    for case in storm:
        assert case["claim_number"].startswith("JVM-CL-2610")
        assert len(case["expected_evidence"]) == 1
        assert case["expected_evidence"][0] not in case["must_not_return"]


def test_new_search_passes_the_three_original_questions_and_word_search_ties_the_first():
    cases = evaluation.load_cases((ORIGINAL,))
    results = evaluation.run(cases)
    new = {o.case_id: o for o in results["new search"]}
    old = {o.case_id: o for o in results["word search (today)"]}
    assert all(o.passed for o in new.values())
    assert not old["rag-001"].passed and "tie" in old["rag-001"].reason
    assert old["rag-002"].passed and old["rag-003"].passed


def test_command_prints_pass_or_fail_for_every_question_for_both_searches(capsys):
    assert evaluation.main() == 0
    out = capsys.readouterr().out
    cases = evaluation.load_cases()
    assert "== word search (today):" in out and "== new search:" in out
    for case in cases:
        lines = [line for line in out.splitlines() if f" {case['id']} " in f" {line} "]
        assert len(lines) == 2, case["id"]
        assert all(line.startswith(("PASS", "FAIL")) for line in lines)


def test_new_search_beats_word_search_on_the_whole_set():
    results = evaluation.run()
    new = sum(o.passed for o in results["new search"])
    old = sum(o.passed for o in results["word search (today)"])
    assert new > old


def test_different_wording_finds_the_repair_estimate(app):
    hits = ConceptEvidenceRetriever(app.state.repositories).search(
        "JVM-CL-260014", "What part of the detached structure needs repair?"
    )
    assert hits[0].evidence_number == "JVM-EV-260041"
    assert all(h.score < hits[0].score for h in hits[1:])


def test_negatives_find_the_opposite_state(app):
    add_storm_claims(app.state.settings.database_path)
    retriever = ConceptEvidenceRetriever(app.state.repositories)
    moving = retriever.search("JVM-CL-260015", "Was the vehicle moving?")
    assert moving[0].evidence_number == "JVM-EV-260043"  # "stationary"
    smashed = retriever.search("JVM-CL-261003", "Were any windows smashed?")
    assert smashed[0].evidence_number == "JVM-EV-261022"  # "all glass is intact"


def test_negation_words_never_drop_a_note():
    notes = [
        {"evidence_number": "N1", "title": "Check", "category": "report", "body": "No mold found."},
        {"evidence_number": "N2", "title": "Photos", "category": "photo", "body": "Carpet out."},
    ]
    assert score_notes("Was there mold?", notes)[0][1] == "N1"
    assert "not" not in tokens("it didn't move") and "mov" in tokens("it didn't move")


def test_never_returns_a_note_from_another_claim(app):
    add_storm_claims(app.state.settings.database_path)
    retriever = ConceptEvidenceRetriever(app.state.repositories)
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    own = {e["evidence_number"] for e in claim["evidence"]}
    for question in ("roof", "Was the vehicle moving?", "windows smashed", "water leaking"):
        assert {h.evidence_number for h in retriever.search("JVM-CL-260014", question)} <= own
    assert retriever.search("JVM-CL-999999", "roof") == []


def test_same_question_same_answer_and_empty_questions_find_nothing(app):
    retriever = ConceptEvidenceRetriever(app.state.repositories)
    first = retriever.search("JVM-CL-260014", "When did the wind begin?")
    assert first == retriever.search("JVM-CL-260014", "When did the wind begin?")
    assert retriever.search("JVM-CL-260014", "") == []
    assert retriever.search("JVM-CL-260014", "the and of?") == []


def test_search_module_uses_no_network_or_ai_client():
    source = (ROOT / "app" / "modernization" / "evidence_search.py").read_text()
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported <= {"__future__", "math", "re", "collections", "dataclasses", "typing", "app"}


def test_stemming_is_small_and_predictable():
    assert stem("roofing") == stem("roof")
    assert stem("replaced") == stem("replace") == stem("replacing")
    assert stem("gas") == "gas"


def test_claim_page_uses_the_new_search(app, client):
    assert isinstance(app.state.retriever, ConceptEvidenceRetriever)
    assert not isinstance(app.state.retriever, KeywordEvidenceRetriever)
    choose_role(client, "eli.brooks")
    text = client.get(
        "/claims/JVM-CL-260014", params={"q": "What part of the detached structure needs repair?"}
    ).text
    hits = text.split("Notes that match", 1)[1].split("</ul>", 1)[0]
    assert re.findall(r"JVM-EV-\d+", hits)[0] == "JVM-EV-260041"
    nothing = client.get("/claims/JVM-CL-260014", params={"q": "zebra"}).text
    assert "No note matches that question" in nothing
    # The hint says what the search is, so nobody reads it as plain word matching.
    assert "Finds notes by meaning" in nothing
    assert "sends nothing to an AI service" in nothing
    assert "Word matching: you get links" not in nothing


def test_contractions_leave_no_word_fragments():
    assert tokens("It can't move and won't start; it didn’t leak") == ["mov", "start", "leak"]
