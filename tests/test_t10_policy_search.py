"""T10: search the claim's own policy, in the loss-date version, by meaning or by keyword."""

from __future__ import annotations

import json
import re
from datetime import date

import httpx
import pytest

from app.modernization import policy_search as ps
from app.modernization.policy_search import (
    NO_CLEAR_MATCH,
    NO_DOCUMENT,
    OK,
    UNKNOWN,
    CachedEmbedder,
    EmbeddingUnavailable,
    PolicySearch,
    TitanEmbedder,
    withhold_from_question,
)
from tests.conftest import choose_role, csrf_from

# A stand-in for Titan: one dimension per idea, so "ceiling" and "water" land near each other
# the way a real embedding would put them. Tests never reach the network.
IDEAS = {
    "water": {"water", "ceiling", "leak", "leaked", "discharge", "plumbing", "seepage", "overflow"},
    "wind": {"wind", "windstorm", "branch", "tree", "fell", "blew", "falling"},
    "theft": {"theft", "stolen", "burglary", "broke"},
}


class IdeaEmbedder:
    name = "ideas"

    def __init__(self):
        self.seen: list[str] = []

    def embed(self, texts):
        self.seen.extend(texts)
        out = []
        for text in texts:
            words = set(ps.words(text))
            out.append([float(len(words & group)) for group in IDEAS.values()] + [0.01])
        return out


class DownEmbedder:
    name = "down"

    def embed(self, texts):
        raise EmbeddingUnavailable("http 503")


@pytest.fixture(scope="module")
def keyword():
    return PolicySearch(ps.DOCUMENT_FOLDERS)


@pytest.fixture
def meaning():
    return PolicySearch(ps.DOCUMENT_FOLDERS, IdeaEmbedder())


LOSS_260014 = date(2026, 10, 24)


def test_search_only_returns_the_claims_own_policy_document(meaning):
    result = meaning.search("JVM-HO-20481", LOSS_260014, "a tree branch fell in the wind")
    assert result.status == OK
    assert result.hits
    assert {hit.document_id for hit in result.hits} == {"JVM-DOC-HO-20481-2026"}


def test_claim_260014_uses_the_original_not_the_later_amendment(meaning):
    before = meaning.search("JVM-HO-20481", LOSS_260014, "wind damage")
    after = meaning.search("JVM-HO-20481", date(2026, 11, 2), "wind damage")
    assert before.document_id == "JVM-DOC-HO-20481-2026"
    assert after.document_id == "JVM-DOC-HO-20481-2026-A1"


def test_meaning_finds_reworded_question_that_keyword_misses(meaning, keyword):
    question = "water came through the ceiling"
    assert keyword.search("JVM-HO-20481", LOSS_260014, question).status == NO_CLEAR_MATCH
    found = meaning.search("JVM-HO-20481", LOSS_260014, question)
    assert found.status == OK
    assert not found.hits[0].weak


def test_keyword_baseline_stays_available(meaning):
    result = meaning.search("JVM-HO-20481", LOSS_260014, "falling branch", mode="keyword")
    assert result.mode == "keyword"
    assert result.status == OK


def test_unknown_policy_says_so_and_returns_no_passage(meaning):
    for policy, loss in (("JVM-HO-22118", date(2026, 3, 1)), ("JVM-HO-17254", date(2025, 7, 19))):
        result = meaning.search(policy, loss, "roof")
        assert result.status == UNKNOWN
        assert result.hits == []
        assert "paper file" in result.message


def test_no_document_on_the_loss_date_returns_nothing(meaning):
    result = meaning.search("JVM-HO-20481", date(2025, 6, 1), "roof")
    assert result.status == NO_DOCUMENT
    assert result.hits == []
    missing = meaning.search("JVM-HO-99999", LOSS_260014, "roof")
    assert missing.status == NO_DOCUMENT
    assert missing.hits == []


def test_no_clear_match_marks_closest_passages_weak(keyword):
    result = keyword.search("JVM-HO-20481", LOSS_260014, "water came through the ceiling")
    assert result.status == NO_CLEAR_MATCH
    assert result.message.startswith("No clear match in this policy")
    assert result.hits and all(hit.weak for hit in result.hits)
    nothing = keyword.search("JVM-HO-20481", LOSS_260014, "zebra")
    assert nothing.status == NO_CLEAR_MATCH
    assert nothing.hits == []


def test_policyholder_details_never_reach_the_embedder():
    embedder = IdeaEmbedder()
    search = PolicySearch(ps.DOCUMENT_FOLDERS, embedder)
    search.search(
        "JVM-HO-20481",
        LOSS_260014,
        "Avery Holloway says water came in at Lantern Pine",
        personal=("Avery Holloway", "418 Lantern Pine Road, Alder Fork, OR"),
    )
    sent = "\n".join(embedder.seen)
    for detail in ("Avery", "Holloway", "Lantern", "Alder Fork", "418 Lantern"):
        assert detail not in sent


def test_withhold_from_question_keeps_ordinary_words():
    clean = withhold_from_question("roof leak at 418 Lantern Pine", ["418 Lantern Pine Road"])
    assert clean.startswith("roof leak at")
    assert "Lantern" not in clean


def test_embedding_outage_falls_back_to_keyword():
    search = PolicySearch(ps.DOCUMENT_FOLDERS, DownEmbedder())
    result = search.search("JVM-HO-20481", LOSS_260014, "falling branch")
    assert result.mode == "keyword"
    assert result.status == OK


def test_cache_embeds_each_text_once(tmp_path):
    inner = IdeaEmbedder()
    cache = CachedEmbedder(inner, tmp_path / "vectors.json")
    cache.embed(["water leak", "wind"])
    cache.embed(["water leak"])
    assert inner.seen == ["water leak", "wind"]
    cache.save()
    reloaded = CachedEmbedder(IdeaEmbedder(), tmp_path / "vectors.json")
    assert reloaded.missing(["water leak", "wind", "hail"]) == ["hail"]


def test_titan_request_shape_and_key_from_env(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json={"embedding": [0.1] * 512})

    monkeypatch.setenv(ps.KEY_ENV, "test-key")
    monkeypatch.delenv(ps.GATEWAY_ENV, raising=False)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    vectors = TitanEmbedder(http=client).embed(["roof leak"])
    assert len(vectors[0]) == 512
    assert seen["body"] == {"inputText": "roof leak", "dimensions": 512, "normalize": True}
    assert "amazon.titan-embed-text-v2:0" in seen["url"]
    assert seen["auth"] == "Bearer test-key"


def test_titan_without_key_is_unavailable(monkeypatch):
    monkeypatch.delenv(ps.KEY_ENV, raising=False)
    with pytest.raises(EmbeddingUnavailable):
        TitanEmbedder().embed(["roof"])


def test_app_defaults_to_keyword_search(app):
    assert app.state.policy_search.mode == "keyword"


def test_adjuster_sees_policy_wording_on_the_claim_page(client):
    choose_role(client, "eli.brooks")
    text = search_policy(client, "JVM-CL-260014", "falling branch")
    assert "Search this claim&#39;s policy" in text or "Search this claim's policy" in text
    assert "JVM-DOC-HO-20481-2026" in text
    # Agnes, 16 Dec: the later amendment is shown as a marked link, never as a search result
    assert not re.search(r"/policy/JVM-DOC-HO-20481-2026-A1\?seq=\d+#passage", text)


def test_unknown_policy_message_on_the_claim_page(client):
    choose_role(client, "eli.brooks")
    text = search_policy(client, "JVM-CL-250871", "hail")
    assert "paper file" in text


def test_other_roles_get_no_policy_search(client):
    choose_role(client, "maya.chen")
    text = search_policy(client, "JVM-CL-260014", "falling branch")
    assert "Search this claim&#39;s policy" not in text
    assert "JVM-DOC-HO-20481-2026" not in text


def test_results_carry_no_decision_wording(meaning):
    result = meaning.search("JVM-HO-20481", LOSS_260014, "water came through the ceiling")
    for text in (result.message, *ps.MESSAGES.values()):
        for word in ("approve", "deny", "denied", "pay "):
            assert word not in text.lower()


def test_titan_goes_through_the_gateway_when_set(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"embedding": [0.1] * 512})

    monkeypatch.setenv(ps.KEY_ENV, "test-key")
    monkeypatch.setenv(ps.GATEWAY_ENV, "https://gateway.example/gateway/")
    client = httpx.Client(transport=httpx.MockTransport(handler))
    TitanEmbedder(http=client).embed(["roof leak"])
    assert seen["url"] == (
        "https://gateway.example/gateway/bedrock/model/amazon.titan-embed-text-v2:0/invoke"
    )


def search_policy(client, claim_number: str, question: str) -> str:
    """The policy search is a POST with the CSRF token (the question never goes in a URL)."""
    token = csrf_from(client.get(f"/claims/{claim_number}"))
    return client.post(
        f"/claims/{claim_number}/policy-search", data={"pq": question, "csrf": token}
    ).text
