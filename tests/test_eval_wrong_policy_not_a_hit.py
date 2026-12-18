"""Charles, 18 Dec: a run that returns a passage from the wrong policy is never a hit, even when
the right passage is also in the top 5."""

from dataclasses import replace

import app.modernization.policy_search as ps
from app.modernization.policy_eval import load_cases, recall_at_5, run_case
from app.modernization.policy_search import PolicySearch


class LeakyKeywordSearch(PolicySearch):
    """Keyword search that slips one passage from another policy in after the right ones."""

    def search(self, *args, **kwargs):
        result = super().search(*args, **kwargs)
        if result.hits:
            stray = replace(result.hits[-1], document_id="JVM-DOC-HO-99999-2026")
            result.hits = [*result.hits[:4], stray]
        return result


def _a_case_keyword_gets_right():
    search = PolicySearch(ps.DOCUMENT_FOLDERS)
    for case in load_cases():
        if "sections" in case:
            row = run_case(search, case, "keyword")
            if row.hit:
                return case
    raise AssertionError("keyword search should get at least one wording case right")


def test_wrong_policy_passage_beside_the_right_one_is_a_miss():
    case = _a_case_keyword_gets_right()
    row = run_case(LeakyKeywordSearch(ps.DOCUMENT_FOLDERS), case, "keyword")
    assert row.wrong_policy
    assert not row.hit
    assert recall_at_5([row]) == 0.0


def test_clean_run_is_still_a_hit():
    case = _a_case_keyword_gets_right()
    row = run_case(PolicySearch(ps.DOCUMENT_FOLDERS), case, "keyword")
    assert row.hit and not row.wrong_policy
