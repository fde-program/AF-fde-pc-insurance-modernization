"""Policy search never sends an AS400 case reference or contact details to the embedding model."""

from datetime import date

import app.modernization.policy_search as ps
from app.modernization.policy_search import PolicySearch, withhold_from_question


class RecordingEmbedder:
    def __init__(self):
        self.sent: list[str] = []

    def embed(self, texts):
        self.sent.extend(texts)
        return [[1.0, 0.0] for _ in texts]


def test_question_loses_legacy_refs_and_contact_details():
    clean = withhold_from_question("AS400-123456 and as400 98765, call 503-555-0100 or a@b.com", ())
    assert "123456" not in clean and "98765" not in clean
    assert "555" not in clean and "a@b.com" not in clean


def test_embedder_never_sees_an_as400_reference():
    embedder = RecordingEmbedder()
    search = PolicySearch(ps.DOCUMENT_FOLDERS, embedder)
    search.search("JVM-HO-20481", date(2026, 10, 24), "roof damage on AS400-000000", mode="meaning")
    assert embedder.sent
    assert not any("AS400" in t.upper() or "000000" in t for t in embedder.sent)
