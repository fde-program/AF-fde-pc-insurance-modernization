"""T10: find the policy wording in the caller's words.

A search always belongs to one claim. It looks only at that claim's policy, and only at the
document version in force on the claim's loss date (Gareth, 14 December). Before ranking
anything it checks what T9 knows about the policy's documents:

- unknown (JVM-HO-22118, 2023/2024 terms): say so, return no passage;
- no document, or none in force on the loss date: say so, return no passage;
- otherwise rank that one document's chunks, by meaning or by keyword (the baseline).

When the best passage scores below the weak cut-off the result is "No clear match in this
policy" and the closest passages are shown marked weak, never as a confident answer.

Chunks come from the Day 6 chunker, which withholds policyholder details before splitting, so
nothing personal is ever embedded. The adjuster's question has the claim's policyholder name
and address taken out before it is embedded. Nothing here logs a question or a passage.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Protocol

import httpx

from app.modernization.chunking import (
    WITHHELD,
    Chunk,
    chunk_policy_document,
    redact_policy_document,
)
from app.modernization.policy_library import (
    UNKNOWN_POLICIES,
    PolicyDocument,
    document_in_force,
    in_force_until,
    is_unknown_term,
    load_documents,
)

KEY_ENV = "AWS_BEARER_TOKEN_BEDROCK"  # name only; the value is read at call time
GATEWAY_ENV = "FDE_GATEWAY_BASE_URL"  # when set, calls go through the program gateway
EMBED_MODEL = "amazon.titan-embed-text-v2:0"
EMBED_DIMS = 512

# Provisional cut-offs. T12 sets the real values from its questions and writes them down here.
MEANING_WEAK_BELOW = 0.35
KEYWORD_WEAK_BELOW = 0.30
TOP_K = 5

OK = "ok"
NO_CLEAR_MATCH = "no_clear_match"
NO_DOCUMENT = "no_document"
UNKNOWN = "unknown"

MESSAGES = {
    NO_CLEAR_MATCH: "No clear match in this policy. The closest passages are shown as weak.",
    NO_DOCUMENT: "There is no policy document for this claim's loss date, so there is no "
    "wording to show.",
    UNKNOWN: "This policy's documents are unknown until the records team confirms them. Check "
    "the paper file: an empty result here does not mean the policy has no such wording.",
}


class Embedder(Protocol):
    name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class EmbeddingUnavailable(RuntimeError):
    """The embedding service could not be reached or refused; fall back to keyword search."""


class TitanEmbedder:
    """Titan Text Embeddings V2 on Bedrock: 512 dimensions, normalized (Day 7 choices)."""

    def __init__(self, region: str | None = None, http: httpx.Client | None = None) -> None:
        self.region = region or os.getenv("AWS_REGION") or "us-east-1"
        self.http = http
        self.name = f"{EMBED_MODEL}@{EMBED_DIMS}"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        token = os.environ.get(KEY_ENV)
        if not token:
            raise EmbeddingUnavailable("no embedding key configured")
        gateway = os.environ.get(GATEWAY_ENV, "").rstrip("/")
        if gateway:  # the FDE gateway (Dec 15): Bedrock embeddings live under /bedrock
            url = f"{gateway}/bedrock/model/{EMBED_MODEL}/invoke"
        else:
            url = f"https://bedrock-runtime.{self.region}.amazonaws.com/model/{EMBED_MODEL}/invoke"
        post = self.http.post if self.http is not None else httpx.post
        vectors = []
        for text in texts:
            body = {"inputText": text, "dimensions": EMBED_DIMS, "normalize": True}
            try:
                response = post(
                    url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=10
                )
            except httpx.HTTPError as exc:
                raise EmbeddingUnavailable(type(exc).__name__) from None
            if response.status_code != 200:
                raise EmbeddingUnavailable(f"http {response.status_code}")
            vectors.append([float(x) for x in response.json()["embedding"]])
        return vectors


class CachedEmbedder:
    """Embeds each distinct text once and keeps the vectors in a JSON file keyed by its hash."""

    def __init__(self, inner: Embedder, cache_path: Path) -> None:
        self.inner = inner
        self.name = inner.name
        self.cache_path = cache_path
        self.vectors: dict[str, list[float]] = {}
        if cache_path.exists():
            self.vectors = json.loads(cache_path.read_text(encoding="utf-8"))

    @staticmethod
    def key(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def missing(self, texts: Iterable[str]) -> list[str]:
        return [t for t in dict.fromkeys(texts) if self.key(t) not in self.vectors]

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        todo = self.missing(texts)
        if todo:
            for text, vector in zip(todo, self.inner.embed(todo), strict=True):
                self.vectors[self.key(text)] = vector
        return [self.vectors[self.key(t)] for t in texts]

    def save(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self.vectors), encoding="utf-8")


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "a an and are as at be by for from has have i in is it its of on or that the this to was "
    "were what when where which who will with my our your we you they did does do".split()
)


def words(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP]


@dataclass(frozen=True, slots=True)
class PolicyHit:
    document_id: str
    seq: int
    section: str
    text: str
    score: float
    weak: bool


@dataclass(slots=True)
class PolicySearchResult:
    status: str
    mode: str  # meaning | keyword
    question: str
    policy_number: str
    loss_date: date
    document_id: str | None = None
    message: str = ""
    hits: list[PolicyHit] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PassageView:
    document_id: str
    policy_number: str
    section: str
    before: str
    passage: str
    after: str
    loss_date: date
    in_force_from: date
    in_force_until: date
    in_force_on_loss_date: bool
    replaces: str | None
    reason: str
    replaced_by: str | None
    replaced_reason: str


def withhold_from_question(question: str, personal: Iterable[str]) -> str:
    """Take the claim's policyholder name and address words out before anything is embedded."""
    clean = question
    for value in personal:
        for part in re.split(r"[\s,]+", value or ""):
            if len(part) > 2 and not part.isdigit():
                clean = re.sub(rf"\b{re.escape(part)}\b", WITHHELD, clean, flags=re.IGNORECASE)
    return clean


class PolicySearch:
    def __init__(self, document_folders: Iterable[Path], embedder: Embedder | None = None):
        self.library = load_documents(document_folders)
        self.embedder = embedder
        self._chunks: dict[str, list[Chunk]] = {}

    @property
    def mode(self) -> str:
        return "meaning" if self.embedder is not None else "keyword"

    def chunks(self, document: PolicyDocument) -> list[Chunk]:
        if document.document_id not in self._chunks:
            text = document.path.read_text(encoding="utf-8") if document.path else ""
            self._chunks[document.document_id] = chunk_policy_document(document.document_id, text)
        return self._chunks[document.document_id]

    def open_passage(
        self, policy_number: str, loss_date: date, document_id: str, seq: int
    ) -> PassageView | None:
        """T11: the document a citation names, with its passage marked, for this claim only."""
        documents = self.library.get(policy_number, [])
        document = next((d for d in documents if d.document_id == document_id), None)
        if document is None or document.path is None:
            return None  # never open another policy's document from this claim
        chunks = self.chunks(document)
        if not 0 <= seq < len(chunks):
            return None
        clean = redact_policy_document(document.path.read_text(encoding="utf-8"))
        chunk = chunks[seq]
        start = clean.find(chunk.text)
        if start < 0:
            return None
        end = start + len(chunk.text)
        replacement = next((d for d in documents if d.replaces == document_id), None)
        return PassageView(
            document_id=document_id,
            policy_number=policy_number,
            section=chunk.section,
            before=clean[:start],
            passage=chunk.text,
            after=clean[end:],
            loss_date=loss_date,
            in_force_from=document.effective,
            in_force_until=in_force_until(document, documents),
            in_force_on_loss_date=document_in_force(documents, loss_date) == document,
            replaces=document.replaces,
            reason=document.reason,
            replaced_by=replacement.document_id if replacement else None,
            replaced_reason=replacement.reason if replacement else "",
        )

    def all_chunks(self) -> list[Chunk]:
        return [c for docs in self.library.values() for d in docs for c in self.chunks(d)]

    def search(
        self,
        policy_number: str,
        loss_date: date,
        question: str,
        *,
        personal: Iterable[str] = (),
        mode: str | None = None,
        limit: int = TOP_K,
    ) -> PolicySearchResult:
        mode = mode or self.mode
        result = PolicySearchResult(
            status=OK,
            mode=mode,
            question=question,
            policy_number=policy_number,
            loss_date=loss_date,
        )
        documents = self.library.get(policy_number, [])
        document = None
        if policy_number in UNKNOWN_POLICIES:
            result.status = UNKNOWN
        elif (document := document_in_force(documents, loss_date)) is None:
            result.status = UNKNOWN if any(is_unknown_term(d) for d in documents) else NO_DOCUMENT
        elif is_unknown_term(document):
            result.status = UNKNOWN
        if result.status != OK or document is None:
            result.message = MESSAGES[result.status]
            return result

        result.document_id = document.document_id
        chunks = self.chunks(document)
        clean = withhold_from_question(question, personal)
        scores = None
        if mode == "meaning" and self.embedder is not None:
            try:
                scores = self._meaning_scores(clean, chunks)
                weak_below = MEANING_WEAK_BELOW
            except EmbeddingUnavailable:
                scores = None  # the desk can't stop: fall back to the keyword baseline
        if scores is None:
            result.mode = "keyword"
            scores = keyword_scores(clean, chunks)
            weak_below = KEYWORD_WEAK_BELOW
        ranked = sorted(zip(scores, chunks, strict=True), key=lambda p: (-p[0], p[1].seq))
        result.hits = [
            PolicyHit(c.doc_id, c.seq, c.section, c.text, round(s, 3), s < weak_below)
            for s, c in ranked[:limit]
        ]
        if not result.hits or result.hits[0].weak:
            result.status = NO_CLEAR_MATCH
            result.message = MESSAGES[NO_CLEAR_MATCH]
            result.hits = [hit for hit in result.hits[:3] if hit.score > 0]
        return result

    def _meaning_scores(self, question: str, chunks: list[Chunk]) -> list[float]:
        vectors = self.embedder.embed([question, *(c.text for c in chunks)])
        return [cosine(vectors[0], v) for v in vectors[1:]]


def keyword_scores(question: str, chunks: list[Chunk]) -> list[float]:
    """Baseline: share of the question's words found in the chunk, 0 to 1."""
    asked = set(words(question))
    if not asked:
        return [0.0 for _ in chunks]
    return [len(asked & set(words(c.text))) / len(asked) for c in chunks]


ROOT = Path(__file__).resolve().parents[2]
DOCUMENT_FOLDERS = (ROOT / "fixtures/policy_documents", ROOT / "fixtures/policy_documents/corpus")
VECTOR_CACHE = ROOT / ".local" / f"policy-vectors-titan-{EMBED_DIMS}.json"
SEARCH_ENV = "LOSS_DESK_POLICY_SEARCH"  # "meaning" turns on search by meaning; else keyword


def build_policy_search() -> PolicySearch:
    """Keyword search unless search by meaning is switched on and every chunk is embedded."""
    search = PolicySearch(DOCUMENT_FOLDERS)
    if os.environ.get(SEARCH_ENV, "").strip().lower() == "meaning":
        cached = CachedEmbedder(TitanEmbedder(), VECTOR_CACHE)
        if not cached.missing(c.text for c in search.all_chunks()):
            search.embedder = cached
    return search
