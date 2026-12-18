"""Day 9: retrieval scorecard (context recall, precision, pollution) and generation scorers."""

from app.modernization.policy_eval import (
    answer_relevance,
    context_precision,
    faithfulness,
    load_cases,
    run,
    scorecard,
)
from app.modernization.policy_search import DOCUMENT_FOLDERS, PolicySearch


def test_context_precision_rewards_relevant_passages_ranked_first():
    assert context_precision([True, False, False]) == 1.0
    assert context_precision([False, True]) == 0.5
    assert context_precision([False, False]) == 0.0


def test_every_answerable_case_has_reference_and_key_facts():
    for case in load_cases():
        if "sections" in case:
            assert case.get("reference") and case.get("claims"), case["id"]


def test_keyword_scorecard_reports_every_retrieval_metric():
    card = scorecard(run(PolicySearch(DOCUMENT_FOLDERS), "keyword"))
    for key in ("recall@5", "context_recall", "context_precision", "pollution"):
        assert 0.0 <= card[key] <= 1.0
    assert card["wrong_policy_runs"] == 0


CONTEXT = ["You must give us notice within 60 days of the loss. The deductible is $1,000."]


def test_faithful_answer_scores_full():
    answer = "Notice must be given within 60 days of the loss. The deductible is $1,000."
    assert faithfulness(answer, CONTEXT) == 1.0


def test_hallucinated_number_and_sentence_lose_faithfulness():
    answer = "Notice must be given within 90 days of the loss. Flood damage is always covered."
    assert faithfulness(answer, CONTEXT) == 0.0


def test_answer_relevance_counts_key_facts_stated():
    case = {"claims": ["notice within 60 days", "$1,000"]}
    assert answer_relevance("Give notice within 60 days.", case) == 0.5
    assert answer_relevance("The weather was nice.", case) == 0.0
