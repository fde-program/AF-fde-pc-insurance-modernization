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
import struct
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
from app.modernization.evidence_prompt import AS400_REF, EMAIL, PHONE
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
# Set from the T12 run (Titan V2, 512 dims, 29 questions): off-topic questions top out at 0.16,
# real questions start at 0.15. Below 0.17 the desk says "no clear match" and shows nothing.
# One cut-off, not two: on this set a separate weak band only turned right answers into misses.
MEANING_WEAK_BELOW = 0.17
MEANING_NOTHING_BELOW = 0.17
KEYWORD_WEAK_BELOW = 0.30
KEYWORD_NOTHING_BELOW = 0.01
TOP_K = 5
HYBRID_DENSE_WEIGHT = 0.5  # alpha: 0.5 weighs meaning and exact words evenly (Day 8)
RRF_K = 60  # reciprocal rank fusion constant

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
    sections: tuple[str, ...] = ()


@dataclass(slots=True)
class PolicySearchResult:
    status: str
    mode: str  # hybrid | rrf | meaning | keyword
    question: str
    policy_number: str
    loss_date: date
    document_id: str | None = None
    message: str = ""
    note: str = ""  # e.g. claim 250902: a limit that never came over
    hits: list[PolicyHit] = field(default_factory=list)
    in_force_from: date | None = None  # Agnes, 16 Dec: effective date shown next to the citation
    later_version: str | None = None  # the next version on file: marked, never hidden or searched
    later_effective: date | None = None
    near_change: bool = False  # loss date within NEAR_CHANGE_DAYS of a version change
    browse_seq: int | None = None  # "not sure" with nothing shown: where the document starts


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


LIMIT_SECTIONS = ("Coverages and limits", "Deductibles")

# Agnes, 16 Dec: a loss date close to a version's effective date is the case a reviewer should
# spot. 14 days is our working number, not a Juniper Vale rule; confirm it with Agnes.
NEAR_CHANGE_DAYS = 14


STREET_SUFFIXES = {
    "road",
    "rd",
    "street",
    "st",
    "lane",
    "ln",
    "avenue",
    "ave",
    "drive",
    "dr",
    "court",
    "ct",
    "way",
    "place",
    "pl",
    "boulevard",
    "blvd",
    "circle",
    "loop",
}


def _drop(text: str, phrase: str) -> str:
    """Withhold a phrase however it's spaced or capitalised."""
    words = r"[\s,_]+".join(re.escape(w) for w in re.split(r"[\s,_]+", phrase.strip()) if w)
    if not words:
        return text
    edge = "[A-Za-z0-9]"  # not \b: an underscore must count as a gap between words
    return re.sub(rf"(?<!{edge}){words}(?!{edge})", WITHHELD, text, flags=re.IGNORECASE)


def withhold_from_question(question: str, personal: Iterable[str]) -> str:
    """Take policyholder details and AS400 case references out before anything is embedded."""
    clean = AS400_REF.sub(WITHHELD, question)
    clean = EMAIL.sub(WITHHELD, PHONE.sub(WITHHELD, clean))
    for value in personal:
        if not value:
            continue
        clean = _drop(clean, value)
        street = value.split(",")[0].split()
        if len(street) > 1 and street[0].isdigit():
            # Charles, 18 Dec: an address goes as a whole, or as its house number and street
            # name, never word by word, so "a tree fell on the road" keeps "road"
            number, name = street[0], street[1:]
            core = name[:-1] if len(name) > 1 and name[-1].lower() in STREET_SUFFIXES else name
            for phrase in (" ".join(street), f"{number} {' '.join(core)}"):
                clean = _drop(clean, phrase)
            for phrase in (" ".join(name), " ".join(core)):
                if len(phrase.split()) > 1:  # a one-word street name is also an ordinary word
                    clean = _drop(clean, phrase)
            clean = _drop(clean, f"{number} {name[0]}")  # even a one-digit house number
        else:  # a name: each part of it
            for part in re.split(r"[\s,]+", value):
                if len(part) > 2:
                    clean = _drop(clean, part)
    return clean


class PolicySearch:
    def __init__(self, document_folders: Iterable[Path], embedder: Embedder | None = None):
        self.library = load_documents(document_folders)
        self.embedder = embedder
        self.default_mode = "meaning"  # T12: meaning-only scored best (26/29); see the eval doc
        self._chunks: dict[str, list[Chunk]] = {}
        self._idf: dict[str, float] | None = None
        self._avg_len = 1.0

    @property
    def mode(self) -> str:
        return self.default_mode if self.embedder is not None else "keyword"

    def chunks(self, document: PolicyDocument) -> list[Chunk]:
        if document.document_id not in self._chunks:
            text = document.path.read_text(encoding="utf-8") if document.path else ""
            self._chunks[document.document_id] = chunk_policy_document(document.document_id, text)
        return self._chunks[document.document_id]

    def open_passage(
        self,
        policy_number: str,
        loss_date: date,
        document_id: str,
        seq: int,
        *,
        withhold_sections: Iterable[str] = (),
        note: str = "",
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
        start = chunk.start  # this chunk's own place, not the first copy of the same words
        if start < 0 or clean[start : start + len(chunk.text)] != chunk.text:
            return None
        end = start + len(chunk.text)
        hidden = set(withhold_sections)
        if hidden & set(chunk.sections):
            return None  # a withheld section is never opened as a citation
        # and never shown around (or overlapping) the citation either: mask by position, since
        # chunks overlap and a withheld chunk's text may be cut at the citation's edges
        cut = [False] * len(clean)
        for other in chunks:
            if hidden & set(other.sections) and other.start >= 0:
                for i in range(other.start, min(len(clean), other.start + len(other.text))):
                    cut[i] = True
        gap = f"[{note or 'withheld'}]"

        def masked(lo: int, hi: int) -> str:
            out: list[str] = []
            for i in range(lo, hi):
                if not cut[i]:
                    out.append(clean[i])
                elif i == lo or not cut[i - 1]:
                    out.append(gap)
            return "".join(out)

        before, passage, after = masked(0, start), masked(start, end), masked(end, len(clean))
        replacement = next((d for d in documents if d.replaces == document_id), None)
        return PassageView(
            document_id=document_id,
            policy_number=policy_number,
            section=chunk.section,
            before=before,
            passage=passage,
            after=after,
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
        withhold_sections: Iterable[str] = (),
        note: str = "",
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
            note=note,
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
        result.in_force_from = document.effective
        later = next((d for d in documents if d.replaces == document.document_id), None)
        if later is not None:
            result.later_version, result.later_effective = later.document_id, later.effective
        # only this version's own changes: when it took effect as an amendment, and when it ends
        changes = ([document.effective] if document.replaces else []) + (
            [later.effective] if later is not None else []
        )
        result.near_change = any(abs((c - loss_date).days) <= NEAR_CHANGE_DAYS for c in changes)
        hidden = set(withhold_sections)
        chunks = [c for c in self.chunks(document) if not hidden & set(c.sections)]
        clean = withhold_from_question(question, personal)
        lexical = self.bm25_scores(clean, chunks)
        dense = None
        if mode in ("meaning", "hybrid", "rrf") and self.embedder is not None:
            try:
                dense = self._meaning_scores(clean, chunks)
            except EmbeddingUnavailable:
                dense = None  # the desk can't stop: fall back to the keyword baseline
        if dense is None:
            result.mode = "keyword"
            scores = lexical
            confidence = keyword_scores(clean, chunks)
            weak_below = KEYWORD_WEAK_BELOW
            nothing_below = KEYWORD_NOTHING_BELOW
        else:
            top = max(lexical, default=0.0) or 1.0
            if mode == "meaning":
                scores = dense
            elif mode == "rrf":  # fuse by rank, so the two score scales never meet
                scores = rrf_scores(dense, lexical)
            else:  # hybrid: dense and BM25 each count half, BM25 scaled to 0..1 for this query
                scores = [
                    HYBRID_DENSE_WEIGHT * d + (1 - HYBRID_DENSE_WEIGHT) * (b / top)
                    for d, b in zip(dense, lexical, strict=True)
                ]
            confidence = dense  # how sure we are comes from meaning, not word counts
            weak_below = MEANING_WEAK_BELOW
            nothing_below = MEANING_NOTHING_BELOW
        ranked = sorted(
            zip(scores, confidence, chunks, strict=True), key=lambda p: (-p[0], p[2].seq)
        )
        result.hits = [
            PolicyHit(
                c.doc_id, c.seq, c.section, c.text, round(s, 3), conf < weak_below, c.sections
            )
            for s, conf, c in ranked[:limit]
        ]
        if not result.hits or result.hits[0].weak:
            result.status = NO_CLEAR_MATCH
            result.message = MESSAGES[NO_CLEAR_MATCH]
            kept = [(h, conf) for h, (_, conf, _) in zip(result.hits[:3], ranked, strict=False)]
            result.hits = [h for h, conf in kept if conf >= nothing_below]
            if not result.hits:  # nothing close enough to show: don't promise weak passages
                result.message = "No clear match in this policy."
                # Gareth, 17 Dec: point somewhere an adjuster can go, never a withheld section
                result.browse_seq = chunks[0].seq if chunks else None
        return result

    def bm25_scores(self, question: str, chunks: list[Chunk]) -> list[float]:
        """Okapi BM25 (k1=1.2, b=0.75), with word rarity measured across the whole library."""
        if self._idf is None:
            every = self.all_chunks()
            df: dict[str, int] = {}
            for chunk in every:
                for word in set(words(chunk.text)):
                    df[word] = df.get(word, 0) + 1
            n = len(every) or 1
            self._idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}
            self._avg_len = sum(len(words(c.text)) for c in every) / n or 1.0
        asked = set(words(question))
        out = []
        for chunk in chunks:
            tokens = words(chunk.text)
            counts: dict[str, int] = {}
            for token in tokens:
                counts[token] = counts.get(token, 0) + 1
            norm = 1.2 * (1 - 0.75 + 0.75 * len(tokens) / self._avg_len)
            out.append(
                sum(
                    self._idf.get(w, 0.0) * counts[w] * 2.2 / (counts[w] + norm)
                    for w in asked
                    if w in counts
                )
            )
        return out

    def _meaning_scores(self, question: str, chunks: list[Chunk]) -> list[float]:
        vectors = self.embedder.embed([question, *(c.text for c in chunks)])
        return [cosine(vectors[0], v) for v in vectors[1:]]


def rrf_scores(*score_lists: list[float], k: int = RRF_K) -> list[float]:
    """Reciprocal Rank Fusion: each list adds 1 / (k + rank) for every chunk, rank from 1."""
    fused = [0.0] * len(score_lists[0])
    for scores in score_lists:
        order = sorted(range(len(scores)), key=lambda i: -scores[i])
        for rank, i in enumerate(order, start=1):
            fused[i] += 1 / (k + rank)
    return fused


def keyword_scores(question: str, chunks: list[Chunk]) -> list[float]:
    """Baseline: share of the question's words found in the chunk, 0 to 1."""
    asked = set(words(question))
    if not asked:
        return [0.0 for _ in chunks]
    return [len(asked & set(words(c.text))) / len(asked) for c in chunks]


ROOT = Path(__file__).resolve().parents[2]
# Week 4 (T26): the storm homes' documents came in their own folder with the claims set.
DOCUMENT_FOLDERS = (
    ROOT / "fixtures/policy_documents",
    ROOT / "fixtures/policy_documents/corpus",
    ROOT / "fixtures/claims_set/policy_documents",
)
VECTOR_CACHE = ROOT / ".local" / f"policy-vectors-titan-{EMBED_DIMS}.json"
SEARCH_ENV = "LOSS_DESK_POLICY_SEARCH"  # "meaning", "hybrid" or "rrf" turns on embeddings


def build_policy_search() -> PolicySearch:
    """Keyword (BM25) search unless embeddings are switched on and vectors have been made.

    Chunks not yet embedded are embedded when first searched. The gateway has a daily request
    allowance, so the whole library isn't embedded up front; if a call is refused, that search
    falls back to BM25.
    """
    search = PolicySearch(DOCUMENT_FOLDERS)
    chosen = os.environ.get(SEARCH_ENV, "").strip().lower()
    if chosen in ("meaning", "hybrid", "rrf"):
        cached = CachedEmbedder(TitanEmbedder(), VECTOR_CACHE)
        if cached.vectors:
            search.embedder = cached
            search.default_mode = chosen
    return search


SNAPSHOT_VECTORS = ROOT / "training/evaluation/policy_vectors_titan512.f16"
SNAPSHOT_KEYS = ROOT / "training/evaluation/policy_vectors_titan512.keys.json"


class SnapshotEmbedder:
    """Offline vectors for the tests and the T12 run: no network, no key.

    A committed float16 copy of the Titan vectors for every chunk and every T12 question,
    looked up by the hash of the text. Text it doesn't hold is "unavailable", like an outage.
    """

    name = f"{EMBED_MODEL}@{EMBED_DIMS} (snapshot)"

    def __init__(self, vectors: Path = SNAPSHOT_VECTORS, keys: Path = SNAPSHOT_KEYS) -> None:
        order = json.loads(keys.read_text(encoding="utf-8"))
        raw = vectors.read_bytes()
        size = EMBED_DIMS * 2
        self.vectors = {
            key: list(struct.unpack(f"<{EMBED_DIMS}e", raw[i * size : (i + 1) * size]))
            for i, key in enumerate(order)
        }

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            return [self.vectors[CachedEmbedder.key(t)] for t in texts]
        except KeyError:
            raise EmbeddingUnavailable("text not in the snapshot") from None


def write_snapshot(vectors: dict[str, list[float]], keys: Iterable[str]) -> None:
    order = sorted(dict.fromkeys(keys))
    data = b"".join(struct.pack(f"<{EMBED_DIMS}e", *vectors[k]) for k in order)
    SNAPSHOT_VECTORS.write_bytes(data)
    SNAPSHOT_KEYS.write_text(json.dumps(order), encoding="utf-8")
