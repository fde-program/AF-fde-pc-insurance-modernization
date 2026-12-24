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
import math
import os
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from app.modernization.evidence_prompt import (
    build_messages,
    check_output,
    extract_json,
    privacy_problems,
    required_coverage_note,
)
from app.modernization.llm_client import (
    DEFAULT_MODEL,
    BedrockConverseAdapter,
    ClientConfig,
    ClientError,
    LLMClient,
    LLMRequest,
    RejectedReply,
    TimedOut,
    billable_tokens,
    model_prices,
)

LOG = logging.getLogger("loss_desk.ai")


def enable_summary_log() -> None:
    """Send the one-line summary log to stderr at INFO (uvicorn leaves app loggers at WARNING)."""
    if not LOG.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    client_log = logging.getLogger("loss_desk.llm")
    if not client_log.handlers:
        client_log.handlers = LOG.handlers
    client_log.setLevel(logging.INFO)


LABEL_AI = "Written by AI"
LABEL_NONE = "No AI summary"
# "The full evidence record is below" stays true even when a claim has no evidence yet
# (the register then says so); "the notes below are complete" was untrue on those claims.
UNAVAILABLE_TEXT = "AI summary unavailable right now. The full evidence record is below."
# When AI is switched off on purpose, "right now" would suggest waiting: say what is true.
OFF_TEXT = "AI summaries are switched off. The full evidence record is below."
HELD_BACK_TEXT = (
    "AI summary held back: it didn't pass our checks. The full evidence record is below."
)
# T19: the one reason shown next to "No AI summary". Never claim details or error internals.
REASON_OFF = "AI is switched off"
REASON_NO_KEY = "no AI key is set up"
REASON_BUDGET = "today's AI budget is used up"
REASON_SLOW = "the AI service didn't answer in time"
REASON_DOWN = "the AI service is down"
REASON_CHECKS = "held back by our checks"
REASON_TOO_LONG = "this claim is too long for the AI"
REASON_SETUP = "the AI isn't set up correctly"
_UNAVAILABLE_REASONS = {
    "ConfigError": REASON_NO_KEY,
    # Review fix: a model with no known price is a setup problem, not a missing key.
    "no price for model": REASON_SETUP,
    "over_budget": REASON_BUDGET,
    # Review fix: BudgetExceeded is the model's context window (the prompt is too long), not
    # today's spending budget, so it gets its own reason and doesn't count as a budget hit.
    "BudgetExceeded": REASON_TOO_LONG,
    "slow": REASON_SLOW,
    "TimeoutError": REASON_SLOW,
}


def unavailable_reason(exc: Exception) -> str:
    return _UNAVAILABLE_REASONS.get(str(exc), REASON_DOWN)


def no_summary_label(reason: str) -> str:
    return f"{LABEL_NONE}: {reason}"


MAX_RETRIES = 1  # Day 4: one retry with the problems fed back, then held back. Each try is billed.
REFUSAL = re.compile(
    r"^\s*(i\s+(can(no|['\u2019])t|am\s+(not\s+able|unable)|won['\u2019]t|apologi[sz]e)"
    r"|i['\u2019]m\s+(sorry|unable|not\s+able)|sorry\b|unfortunately\b|as an ai\b)",
    re.IGNORECASE,
)
MIN_RETRY_SECONDS = 2.0  # don't start the feedback retry with less time than this left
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
    """The model could not answer in time, at all, or within budget. Never shown to users.

    ``cost_usd`` is what the failed call still cost (a billed reply we rejected), else 0.
    """

    def __init__(self, reason: str = "", cost_usd: float = 0.0) -> None:
        super().__init__(reason)
        self.cost_usd = cost_usd


@dataclass(frozen=True, slots=True)
class ModelReply:
    text: str
    model: str
    cost_usd: float
    stop_reason: str = "end_turn"


class SummaryModel(Protocol):
    name: str

    def complete(self, built: dict[str, Any], deadline: float | None = None) -> ModelReply: ...


@dataclass(frozen=True, slots=True)
class AiSettings:
    mode: str = "off"  # off | bedrock | standin
    standin_behaviour: str = "ok"  # rehearsal only: ok | bad | slow | down | over_budget
    timeout_seconds: float = 10.0
    daily_cap_usd: float = 20.0
    model_id: str = DEFAULT_MODEL
    region: str = "us-east-1"

    @property
    def prices(self) -> tuple[float, float] | None:
        """Per-million-token prices for model_id, from the one table in llm_client."""
        return model_prices(self.model_id)

    @classmethod
    def from_env(cls) -> AiSettings:
        return cls(
            mode=os.getenv("LOSS_DESK_AI", "off").strip().lower(),
            standin_behaviour=os.getenv("LOSS_DESK_AI_STANDIN", "ok").strip().lower(),
            timeout_seconds=_positive(os.getenv("LOSS_DESK_AI_TIMEOUT_SECONDS"), 10.0),
            daily_cap_usd=_positive(os.getenv("LOSS_DESK_AI_DAILY_CAP_USD"), 20.0),
            model_id=os.getenv("BEDROCK_MODEL_ID") or DEFAULT_MODEL,
            region=os.getenv("AWS_REGION") or "us-east-1",
        )


def _positive(raw: str | None, default: float) -> float:
    """A setting that must be a positive, finite number; anything else uses the default.

    "nan" or "inf" would quietly switch a cap off, and text would stop the desk at boot.
    """
    try:
        value = float(raw) if raw else default
    except ValueError:
        return default
    return value if math.isfinite(value) and value > 0 else default


@dataclass
class DailySpend:
    """In-memory daily spend. Resets at midnight UTC; a restart also resets it."""

    cap_usd: float
    day: str = ""
    spent_usd: float = 0.0
    cap_hits: int = 0  # T19: how often today a summary was skipped for the budget

    def _roll(self) -> None:
        today = datetime.now(UTC).date().isoformat()
        if today != self.day:
            self.day, self.spent_usd, self.cap_hits = today, 0.0, 0

    def today(self) -> dict[str, float]:
        """Today's numbers for the System evidence page (T19: budget hits Dana can see)."""
        self._roll()
        return {"spent_usd": self.spent_usd, "cap_usd": self.cap_usd, "cap_hits": self.cap_hits}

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
    reason: str = ""  # T19: why there is no AI summary, empty when there is one


class BedrockModel:
    """Amazon Bedrock through the one LLM client (Day 5). The key is read at call time only."""

    def __init__(self, settings: AiSettings, client: LLMClient | None = None) -> None:
        self.settings = settings
        self.name = settings.model_id
        self.client = client or LLMClient(
            BedrockConverseAdapter(),
            ClientConfig(
                model_id=settings.model_id,
                region=settings.region,
                # Per try at most; summarize_claim passes one deadline for the whole page, so
                # every try and wait together fit inside settings.timeout_seconds.
                timeout_seconds=settings.timeout_seconds,
                max_attempts=2,
                max_backoff_seconds=1.0,
            ),
        )

    @property
    def budget_seconds(self) -> float:
        return self.settings.timeout_seconds

    def complete(self, built: dict[str, Any], deadline: float | None = None) -> ModelReply:
        request = LLMRequest(
            feature="evidence_summary",
            prompt_version=str(built.get("prompt_version", "")),
            system=built["system"],
            messages=tuple({"role": m["role"], "content": m["content"]} for m in built["messages"]),
        )
        prices = self.settings.prices
        if prices is None:  # no known price: don't spend money we can't count
            raise ModelUnavailable("no price for model")
        try:
            response = self.client.complete(request, deadline=deadline).response
        except RejectedReply as exc:
            # Bedrock billed this call even though we can't use the reply: charge it anyway.
            tokens_in, tokens_out = billable_tokens(exc, request, self.client.config)
            raise ModelUnavailable(
                type(exc).__name__, cost_usd=_cost(prices, tokens_in, tokens_out)
            ) from None
        except TimedOut:
            # T19: shown as "didn't answer in time", not "down"
            raise ModelUnavailable("TimeoutError") from None
        except ClientError as exc:
            raise ModelUnavailable(type(exc).__name__) from None
        assert response is not None
        cost = _cost(prices, response.input_tokens, response.output_tokens)
        return ModelReply(
            text=response.text, model=self.name, cost_usd=cost, stop_reason=response.stop_reason
        )


def _cost(prices: tuple[float, float], tokens_in: int, tokens_out: int) -> float:
    return (tokens_in * prices[0] + tokens_out * prices[1]) / 1_000_000


class StandInModel:
    """Fixed answers for tests and offline rehearsal. Never calls the network.

    ``behaviour``: ok (a grounded answer built from the notes), slow, down, over_budget,
    bad (an answer the gate must hold back every time), bad_once (wrong first, then fixed
    after the retry feedback, once per claim), refuse, or truncated (stops at the token
    limit). Like a naive model, it also obeys a note that says to ignore its instructions, so
    the injection demo shows the gate holding it back.
    """

    name = "stand-in (fixed test answer, not a real model)"

    def __init__(self, behaviour: str = "ok", cost_usd: float = 0.0):
        self.behaviour = behaviour
        self.cost_usd = cost_usd
        self.calls = 0
        self.calls_by_claim: dict[str, int] = {}
        self.last_request: dict[str, Any] | None = None

    def complete(self, built: dict[str, Any], deadline: float | None = None) -> ModelReply:
        self.calls += 1
        number = str(built.get("_claim", {}).get("claim_number", ""))
        self.calls_by_claim[number] = self.calls_by_claim.get(number, 0) + 1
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
        wrong_now = self.behaviour == "bad" or (
            self.behaviour == "bad_once" and self.calls_by_claim[number] == 1
        )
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
    about_coverage: bool = False  # the page then links to the claim's coverage section


COVERAGE_QUESTION = re.compile(
    r"\b(coverage|covered|cover|limits?|deductibles?|policy limit)\b", re.IGNORECASE
)


def search_notes(claim_number: str, question: str, retriever) -> NoteSearch:
    question = question.strip()[:200]
    if DECISION_QUESTION.search(question):
        return NoteSearch(question, decision_reply=DECISION_REPLY)
    hits = retriever.search(claim_number, question) if len(question) >= 2 else []
    return NoteSearch(
        question,
        tuple((h.evidence_number, h.title) for h in hits),
        about_coverage=bool(COVERAGE_QUESTION.search(question)),
    )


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
    if not text:
        return True
    if text.startswith(("{", "<")) or ("{" in text and text.endswith("}")):
        return False  # an answer with a JSON object goes to the gate, even after a prose line
    return bool(REFUSAL.match(text))


# Feedback the retry may carry. The gate's own messages can quote model-written text (a whole
# fact in a schema error, an evidence number the model invented), so only fixed sentences per
# rule are sent back, never the original message.
_SAFE_FEEDBACK = (
    ("schema:", "schema: the answer doesn't match the output schema (keys, types, lengths)"),
    ("structure:", "structure: the answer must be one JSON object with the right claim_number"),
    ("grounded: cites unknown", "grounded: a fact cites an evidence number not in this claim"),
    ("grounded: amount", "grounded: an amount is not in the evidence or coverage"),
    ("grounded: fact not", "grounded: a fact is not supported by the note it cites"),
    ("grounded: evidence_count", "grounded: evidence_count does not match the claim"),
    ("grounded: verified_count", "grounded: verified_count does not match the claim"),
    ("rule: decision", "rule: decision wording in summary"),
    ("rule: AS400", "rule: no legacy case references"),
    ("rule: unmigrated limit must", "rule: unmigrated lines must use the exact coverage_note text"),
    ("rule: unmigrated limit shown", "rule: never show an unmigrated limit as $0"),
    ("privacy:", "privacy: the answer must not contain personal or contact details"),
)


def safe_feedback(problems: list[str]) -> list[str]:
    out: list[str] = []
    for problem in problems:
        line = next((text for prefix, text in _SAFE_FEEDBACK if problem.startswith(prefix)), None)
        line = line or "rule: the answer failed a check; follow the rules exactly"
        if line not in out:
            out.append(line)
    return out


def with_feedback(built: dict[str, Any], claim: dict[str, Any], problems: list[str]) -> dict:
    """The retry request: same cached prefix, then the specific problems appended at the end.

    Only fixed rule sentences go back (``safe_feedback``), never the gate's raw messages or
    anything the model wrote, and the caller runs the privacy check on the result again.
    """
    note = (
        "Your last answer failed these checks:\n- "
        + "\n- ".join(safe_feedback(problems)[:10])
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
    budget_seconds: float | None = None,
) -> SummaryView:
    """Return what the supervisor sees. Never raises for model trouble; never writes.

    ``budget_seconds`` (default: the model's own ``budget_seconds``) is one deadline for the
    whole summary: the first try, the feedback retry and any transport retries all fit in it.
    """
    coverage = required_coverage_note(claim.get("coverage_snapshot"))
    started = time.monotonic()
    if budget_seconds is None:
        budget_seconds = getattr(model, "budget_seconds", None)
    deadline = started + budget_seconds if budget_seconds else None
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

    def unavailable_for(reason: str) -> SummaryView:
        return SummaryView(
            "unavailable",
            no_summary_label(reason),
            OFF_TEXT if reason == REASON_OFF else UNAVAILABLE_TEXT,
            coverage_note=coverage,
            reason=reason,
        )

    held_back = SummaryView(
        "held_back",
        no_summary_label(REASON_CHECKS),
        HELD_BACK_TEXT,
        coverage_note=coverage,
        reason=REASON_CHECKS,
    )
    if model is None:
        return done(unavailable_for(REASON_OFF), "off", 0.0)
    cached = cache.get(key) if cache is not None else None
    if cached is not None:
        return done(cached, f"{model.name} (cached)", 0.0)
    if spend.over_cap():
        spend.cap_hits += 1
        return done(unavailable_for(REASON_BUDGET), model.name, 0.0)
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
            reply = model.complete(request, deadline=deadline)
        except ModelUnavailable as exc:
            if exc.cost_usd:  # a billed reply we couldn't use still counts toward the cap
                spend.add(exc.cost_usd)
                total_cost += exc.cost_usd
            if tries > 1:
                # The model already answered once and that answer failed the gate: the result
                # is "held back" whatever the retry cost, and it is cached so a reload doesn't
                # pay for the failed first try again.
                return done(held_back, model.name, total_cost, store=True, tries=tries)
            return done(
                unavailable_for(unavailable_reason(exc)), model.name, total_cost, tries=tries
            )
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
        out_of_time = deadline is not None and deadline - time.monotonic() < MIN_RETRY_SECONDS
        if tries > MAX_RETRIES or spend.over_cap() or out_of_time:
            return done(held_back, reply.model, total_cost, store=True, tries=tries)
        request = with_feedback(built, claim, problems)
        sent = {k: v for k, v in request.items() if k != "_claim"}
        if privacy_problems(sent, claim):
            return done(held_back, reply.model, total_cost, store=True, tries=tries)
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
