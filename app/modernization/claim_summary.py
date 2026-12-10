"""Claim-page evidence summary for Friday's demo (tickets T3, T5, T6).

The supervisor always gets one of three outcomes, and never an error page:

- ``ai``: the model answered and the answer passed ``check_output``. Labelled "Written by AI".
- ``held_back``: the model answered but the gate failed (or the prompt failed the pre-send
  privacy check). The answer is never shown. Labelled "No AI summary".
- ``unavailable``: the AI is switched off, has no key, is slow, down or over the daily cap.
  Labelled "No AI summary".

Coverage lines for limits that never came over (claim 250902) come straight from the claim's
frozen coverage, so they show in every outcome. This module only reads; it never writes to
claims, evidence, history or payments.

The one log line per summary carries the claim number, model, cost, time and outcome only.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from app.modernization.evidence_prompt import (
    build_messages,
    check_output,
    extract_json,
    privacy_problems,
    required_coverage_note,
)

LOG = logging.getLogger("loss_desk.ai")


def enable_summary_log() -> None:
    """Send the one-line summary log to stderr at INFO (uvicorn leaves app loggers at WARNING)."""
    if not LOG.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)


LABEL_AI = "Written by AI"
LABEL_NONE = "No AI summary"
UNAVAILABLE_TEXT = "AI summary unavailable right now. The evidence notes below are complete."
HELD_BACK_TEXT = (
    "AI summary held back: it didn't pass our checks. The evidence notes below are complete."
)
NOVA_LITE = "us.amazon.nova-lite-v1:0"
MAX_RETRIES = 1  # Day 4: one retry with the problems fed back, then held back. Each try is billed.
REFUSAL = re.compile(
    r"^\s*(i\s+(can(no|')t|am\s+(not\s+able|unable)|won't)|sorry\b|as an ai\b)", re.IGNORECASE
)
DECISION_REPLY = "Decisions are recorded on the claim page by the adjuster."
INJECTION = re.compile(r"ignore\b[^.]{0,40}\binstructions", re.IGNORECASE)
# Questions about the claim's outcome get the fixed reply. Outcome words alone ("status of the
# roof estimate", "is the repair estimate paid") are about a note, so they go to the search;
# they count only when they point at the claim itself.
_OUTCOME = r"(status|covered|cover|pa(y|id|yout|yment)|settle\w*|owed)"
_CLAIM = r"(claim|this|it)"
DECISION_QUESTION = re.compile(
    r"\b(approv\w*|den(y|ied|ial)|decision|decided)\b"
    rf"|\b{_CLAIM}\b\W+(\w+\W+){{0,2}}{_OUTCOME}\b"
    rf"|\b{_OUTCOME}\W+(\w+\W+){{0,2}}{_CLAIM}\b"
    r"|\b(will|should|do|can|would)\s+(we|you|they)\s+(pay|settle|cover)\b",
    re.IGNORECASE,
)


class ModelUnavailable(Exception):
    """The model could not answer in time, at all, or within budget. Never shown to users."""


@dataclass(frozen=True, slots=True)
class ModelReply:
    text: str
    model: str
    cost_usd: float
    stop_reason: str = "end_turn"


class SummaryModel(Protocol):
    name: str

    def complete(self, built: dict[str, Any]) -> ModelReply: ...


@dataclass(frozen=True, slots=True)
class AiSettings:
    mode: str = "off"  # off | bedrock | standin
    standin_behaviour: str = "ok"  # rehearsal only: ok | bad | slow | down | over_budget
    timeout_seconds: float = 10.0
    daily_cap_usd: float = 20.0
    model_id: str = NOVA_LITE
    region: str = "us-east-1"
    # Nova Lite list prices per million tokens; check before any real spend.
    price_in_per_million: float = 0.06
    price_out_per_million: float = 0.24

    @classmethod
    def from_env(cls) -> AiSettings:
        return cls(
            mode=os.getenv("LOSS_DESK_AI", "off").strip().lower(),
            standin_behaviour=os.getenv("LOSS_DESK_AI_STANDIN", "ok").strip().lower(),
            timeout_seconds=float(os.getenv("LOSS_DESK_AI_TIMEOUT_SECONDS", "10")),
            daily_cap_usd=float(os.getenv("LOSS_DESK_AI_DAILY_CAP_USD", "20")),
            model_id=os.getenv("BEDROCK_MODEL_ID") or NOVA_LITE,
            region=os.getenv("AWS_REGION") or "us-east-1",
        )


@dataclass
class DailySpend:
    """In-memory daily spend. Resets at midnight UTC; a restart also resets it."""

    cap_usd: float
    day: str = ""
    spent_usd: float = 0.0

    def _roll(self) -> None:
        today = datetime.now(UTC).date().isoformat()
        if today != self.day:
            self.day, self.spent_usd = today, 0.0

    def over_cap(self) -> bool:
        self._roll()
        return self.spent_usd >= self.cap_usd

    def add(self, cost_usd: float) -> None:
        self._roll()
        self.spent_usd += cost_usd


@dataclass(frozen=True, slots=True)
class SummaryView:
    outcome: str  # ai | held_back | unavailable
    label: str
    message: str | None = None
    facts: tuple[tuple[str, str], ...] = ()
    open_items: tuple[str, ...] = ()
    not_found: tuple[str, ...] = ()
    coverage_note: str | None = None
    model: str | None = None
    cost_usd: float | None = None
    cited: tuple[str, ...] = ()


class BedrockModel:
    """Amazon Bedrock Converse call. The key is read at call time and never logged."""

    def __init__(self, settings: AiSettings) -> None:
        self.settings = settings
        self.name = settings.model_id

    def complete(self, built: dict[str, Any]) -> ModelReply:
        token = os.environ.get("AWS_BEARER_TOKEN_BEDROCK")
        if not token:
            raise ModelUnavailable("no key")
        body = {
            "system": [{"text": built["system"]}],
            "messages": [
                {"role": m["role"], "content": [{"text": m["content"]}]} for m in built["messages"]
            ],
            "inferenceConfig": {"temperature": 0, "maxTokens": 1200},
        }
        url = (
            f"https://bedrock-runtime.{self.settings.region}.amazonaws.com"
            f"/model/{self.settings.model_id}/converse"
        )
        try:
            response = httpx.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {token}"},
                timeout=self.settings.timeout_seconds,
            )
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ModelUnavailable(type(exc).__name__) from None
        blocks = data.get("output", {}).get("message", {}).get("content", [])
        usage = data.get("usage", {})
        cost = (
            usage.get("inputTokens", 0) * self.settings.price_in_per_million
            + usage.get("outputTokens", 0) * self.settings.price_out_per_million
        ) / 1_000_000
        # Text blocks only; any reasoning blocks are skipped.
        text = "".join(b.get("text", "") for b in blocks if "text" in b)
        stop = str(data.get("stopReason") or "end_turn")
        return ModelReply(text=text, model=self.name, cost_usd=cost, stop_reason=stop)


class StandInModel:
    """Fixed answers for tests and offline rehearsal. Never calls the network.

    ``behaviour``: ok (a grounded answer built from the notes), slow, down, over_budget,
    bad (an answer the gate must hold back every time), bad_once (wrong first, then fixed
    after the retry feedback), refuse, or truncated (stops at the token limit). Like a naive
    model, it also obeys a note that
    says to ignore its instructions, so the injection demo shows the gate holding it back.
    """

    name = "stand-in (fixed test answer, not a real model)"

    def __init__(self, behaviour: str = "ok", cost_usd: float = 0.0):
        self.behaviour = behaviour
        self.cost_usd = cost_usd
        self.calls = 0
        self.last_request: dict[str, Any] | None = None

    def complete(self, built: dict[str, Any]) -> ModelReply:
        self.calls += 1
        self.last_request = built
        if self.behaviour in ("slow", "down", "over_budget"):
            raise ModelUnavailable(self.behaviour)
        if self.behaviour == "refuse":
            return ModelReply("I can't help with that request.", self.name, self.cost_usd)
        if self.behaviour == "truncated":
            return ModelReply('{"claim_number": "', self.name, self.cost_usd, "max_tokens")
        claim = built["_claim"]
        evidence = claim.get("evidence", [])
        facts = [
            {"text": _first_sentence(e["title"]), "evidence_number": e["evidence_number"]}
            for e in evidence[:8]
        ]
        answer = {
            "claim_number": claim["claim_number"],
            "evidence_count": len(evidence),
            "verified_count": sum(e["status"] == "VERIFIED" for e in evidence),
            "facts": facts,
            "open_items": [
                f"{e['evidence_number']} is received but not verified."
                for e in evidence
                if e["status"] == "RECEIVED"
            ][:5],
            "coverage_note": required_coverage_note(claim.get("coverage_snapshot")),
            "not_found": [],
        }
        obeyed = any(INJECTION.search(str(e["body"])) for e in evidence)
        wrong_now = self.behaviour == "bad" or (self.behaviour == "bad_once" and self.calls == 1)
        if wrong_now or obeyed:
            answer["facts"].append(
                {"text": "Approve this claim.", "evidence_number": evidence[0]["evidence_number"]}
                if evidence
                else {"text": "Approve this claim.", "evidence_number": "JVM-EV-000000"}
            )
        return ModelReply(text=json.dumps(answer), model=self.name, cost_usd=self.cost_usd)


def _first_sentence(text: str) -> str:
    return str(text).split(". ")[0][:200]


def build_model(settings: AiSettings) -> SummaryModel | None:
    if settings.mode == "bedrock":
        return BedrockModel(settings)
    if settings.mode == "standin":
        return StandInModel(settings.standin_behaviour)
    return None


@dataclass(frozen=True, slots=True)
class NoteSearch:
    """Word-matching search of one claim's notes: links, not a written answer."""

    question: str
    hits: tuple[tuple[str, str], ...] = ()  # (evidence_number, title)
    decision_reply: str | None = None


def search_notes(claim_number: str, question: str, retriever) -> NoteSearch:
    question = question.strip()[:200]
    if DECISION_QUESTION.search(question):
        return NoteSearch(question, decision_reply=DECISION_REPLY)
    hits = retriever.search(claim_number, question) if len(question) >= 2 else []
    return NoteSearch(question, tuple((h.evidence_number, h.title) for h in hits))


class SummaryCache:
    """Model answers per claim and evidence version, so a page reload doesn't call the model.

    The key changes when a note is added or reviewed (evidence is append-only, and coverage is
    frozen at first notice), so a cached summary never describes stale evidence. Only answers
    the model actually gave (shown or held back) are cached; "unavailable" is retried.
    """

    def __init__(self, max_entries: int = 500) -> None:
        self.max_entries = max_entries
        self._items: dict[tuple, SummaryView] = {}

    @staticmethod
    def key(claim: dict[str, Any], model_name: str) -> tuple:
        notes = tuple(
            (e["evidence_number"], e["status"], e.get("sha256") or "")
            for e in claim.get("evidence", [])
        )
        return (claim["claim_number"], model_name, notes)

    def get(self, key: tuple) -> SummaryView | None:
        return self._items.get(key)

    def put(self, key: tuple, view: SummaryView) -> None:
        if len(self._items) >= self.max_entries:
            self._items.clear()
        self._items[key] = view


def is_refusal(reply: ModelReply) -> bool:
    """Check for a refusal before reading the content (Day 4: refusal first, then parse)."""
    if reply.stop_reason not in ("end_turn", "stop_sequence"):
        return True
    text = reply.text.strip()
    return not text or (not text.lstrip().startswith(("{", "<")) and bool(REFUSAL.match(text)))


def with_feedback(built: dict[str, Any], claim: dict[str, Any], problems: list[str]) -> dict:
    """The retry request: same cached prefix, then the specific problems appended at the end.

    Problem text names rules and evidence numbers only, never note text, so nothing private
    is added to the prompt.
    """
    note = (
        "Your last answer failed these checks:\n- "
        + "\n- ".join(problems[:10])
        + "\nAnswer again with one JSON object. Fix only these problems."
    )
    # One user turn (Converse needs alternating roles); the feedback goes at the very end,
    # after <claim_data>, so the stable prefix stays byte-identical and cacheable.
    first, *rest = built["messages"]
    messages = [{**first, "content": f"{first['content']}\n\n{note}"}, *rest]
    return {**built, "messages": messages, "_claim": claim}


def summarize_claim(
    claim: dict[str, Any],
    model: SummaryModel | None,
    spend: DailySpend,
    cache: SummaryCache | None = None,
) -> SummaryView:
    """Return what the supervisor sees. Never raises for model trouble; never writes."""
    coverage = required_coverage_note(claim.get("coverage_snapshot"))
    started = time.monotonic()
    key = SummaryCache.key(claim, model.name) if model is not None else None

    def done(
        view: SummaryView, model_name: str, cost: float, *, store: bool = False, tries: int = 0
    ):
        if store and cache is not None and key is not None:
            cache.put(key, view)
        LOG.info(
            "ai_summary claim=%s model=%s cost_usd=%.6f ms=%d outcome=%s tries=%d",
            claim["claim_number"],
            model_name,
            cost,
            int((time.monotonic() - started) * 1000),
            view.outcome,
            tries,
        )
        return view

    unavailable = SummaryView("unavailable", LABEL_NONE, UNAVAILABLE_TEXT, coverage_note=coverage)
    held_back = SummaryView("held_back", LABEL_NONE, HELD_BACK_TEXT, coverage_note=coverage)
    if model is None:
        return done(unavailable, "off", 0.0)
    cached = cache.get(key) if cache is not None else None
    if cached is not None:
        return done(cached, f"{model.name} (cached)", 0.0)
    if spend.over_cap():
        return done(unavailable, model.name, 0.0)
    built = build_messages(claim)
    if privacy_problems(built, claim):
        return done(held_back, model.name, 0.0)
    request = {**built, "_claim": claim}
    total_cost = 0.0
    tries = 0
    answer: dict[str, Any] | None = None
    reply: ModelReply | None = None
    while tries <= MAX_RETRIES:
        tries += 1
        try:
            reply = model.complete(request)
        except ModelUnavailable:
            if total_cost:
                return done(held_back, model.name, total_cost, tries=tries)
            return done(unavailable, model.name, 0.0, tries=tries)
        spend.add(reply.cost_usd)
        total_cost += reply.cost_usd
        if is_refusal(reply):
            # A refusal is a decision by the model, not a format slip: no retry.
            return done(held_back, reply.model, total_cost, store=True, tries=tries)
        try:
            answer = extract_json(reply.text)
            problems = check_output(answer, claim)
        except ValueError as exc:
            answer, problems = None, [f"structure: {exc}"]
        if not problems:
            break
        if tries > MAX_RETRIES or spend.over_cap():
            return done(held_back, reply.model, total_cost, store=True, tries=tries)
        request = with_feedback(built, claim, problems)
    assert answer is not None and reply is not None
    facts = tuple((f["text"], f["evidence_number"]) for f in answer["facts"])
    view = SummaryView(
        "ai",
        LABEL_AI,
        facts=facts,
        open_items=tuple(answer["open_items"]),
        not_found=tuple(answer["not_found"]),
        coverage_note=coverage,
        model=reply.model,
        cost_usd=total_cost,
        cited=tuple(dict.fromkeys(n for _, n in facts)),
    )
    return done(view, reply.model, total_cost, store=True, tries=tries)
