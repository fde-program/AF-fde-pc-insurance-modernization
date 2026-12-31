"""T26: the policy search reads the storm homes' folder too, and Week 2's results stay the same."""

from __future__ import annotations

from datetime import date

import app.modernization.policy_search as ps
from app.modernization.policy_search import PolicySearch


def test_a_storm_home_only_in_the_new_folder_is_found():
    # RB-7813 (practice_28.jsonl) is on JVM-HO-70635, whose documents are only in the new folder.
    assert not list((ps.ROOT / "fixtures/policy_documents").glob("JVM-DOC-HO-70635*"))
    result = PolicySearch(ps.DOCUMENT_FOLDERS).search(
        "JVM-HO-70635", date(2026, 10, 29), "Is wind damage to a detached workshop covered?"
    )
    assert result.status == ps.OK
    assert result.document_id.startswith("JVM-DOC-HO-70635")
    assert result.hits


def test_the_old_folders_come_first_and_are_unchanged():
    assert ps.DOCUMENT_FOLDERS[:2] == (
        ps.ROOT / "fixtures/policy_documents",
        ps.ROOT / "fixtures/policy_documents/corpus",
    )
    assert ps.DOCUMENT_FOLDERS[2] == ps.ROOT / "fixtures/claims_set/policy_documents"
