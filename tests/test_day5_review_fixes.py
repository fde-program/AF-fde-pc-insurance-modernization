"""Fixes from the Day 4/5 PR reviews. One test (or more) per finding, all offline."""

from __future__ import annotations

import json
import logging

import httpx
import pytest

from app.modernization.claim_summary import (
    AiSettings,
    BedrockModel,
    DailySpend,
    ModelReply,
    ModelUnavailable,
    SummaryCache,
    is_refusal,
    safe_feedback,
    summarize_claim,
)
from app.modernization.evidence_prompt import check_output, privacy_problems
from app.modernization.llm_client import (
    KEY_ENV,
    BedrockConverseAdapter,
    ClientConfig,
    LLMClient,
    LLMRequest,
    LLMResponse,
    PermanentError,
    TransientError,
)

FAKE_KEY = "fake-test-key-not-real-0000"


def _claim(app, number="JVM-CL-260014"):
    return app.state.repositories.get_claim(number)


class Scripted:
    """Summary model that answers from a script; records every request it was sent."""

    name = "scripted"

    def __init__(self, *steps, budget=None):
        self.steps = list(steps)
        self.requests = []
        if budget is not None:
            self.budget_seconds = budget

    def complete(self, built, deadline=None):
        self.requests.append(built)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return ModelReply(step, self.name, 0.001)


def _valid_answer(claim):
    evidence = claim["evidence"]
    return {
        "claim_number": claim["claim_number"],
        "evidence_count": len(evidence),
        "verified_count": sum(e["status"] == "VERIFIED" for e in evidence),
        "facts": [
            {"text": e["title"].split(". ")[0][:200], "evidence_number": e["evidence_number"]}
            for e in evidence[:8]
        ],
        "open_items": [
            f"{e['evidence_number']} is received but not verified."
            for e in evidence
            if e["status"] == "RECEIVED"
        ][:5],
        "coverage_note": None,
        "not_found": [],
    }


# ---- 1. the retry prompt never carries model-written or private text -------------------------
def test_retry_feedback_never_quotes_the_model(app):
    claim = _claim(app)
    bad = _valid_answer(claim)
    leaked = f"{claim['holder_name']} at {claim['property_address']} AS400-123456 " * 20
    bad["facts"][0]["text"] = leaked  # too long: the schema error quotes it
    problems = check_output(bad, claim)
    assert any(claim["holder_name"] in p for p in problems)  # the raw message does quote it
    model = Scripted(json.dumps(bad), json.dumps(_valid_answer(claim)))
    summarize_claim(claim, model, DailySpend(cap_usd=1))
    retry = json.dumps({k: v for k, v in model.requests[1].items() if k != "_claim"})
    assert claim["holder_name"] not in retry and "AS400-123456" not in retry
    assert (
        privacy_problems({k: v for k, v in model.requests[1].items() if k != "_claim"}, claim) == []
    )


def test_safe_feedback_is_fixed_text_only():
    out = safe_feedback(
        ["schema: 'Jane Roe 12 Elm St' is too long", "grounded: cites unknown evidence X1"]
    )
    assert all("Jane" not in line and "X1" not in line for line in out)
    assert safe_feedback(["something new: weird"]) == [
        "rule: the answer failed a check; follow the rules exactly"
    ]


# ---- 2. one deadline for both tries ---------------------------------------------------------
def test_no_feedback_retry_when_time_is_short(app, monkeypatch):
    claim = _claim(app)
    clock = iter([0.0, 9.0, 9.0, 9.0, 9.0, 9.0])
    monkeypatch.setattr("app.modernization.claim_summary.time.monotonic", lambda: next(clock, 9.0))
    model = Scripted("not json", json.dumps(_valid_answer(claim)), budget=10)
    view = summarize_claim(claim, model, DailySpend(cap_usd=1))
    assert view.outcome == "held_back" and len(model.requests) == 1


def test_client_never_starts_a_try_past_the_deadline():
    now = [0.0]

    class Slow:
        name = "slow"
        calls = 0

        def send(self, request, config, timeout=None):
            self.calls += 1
            assert timeout is not None and timeout <= 3.0
            now[0] += timeout
            raise TransientError("timeout")

    adapter = Slow()
    client = LLMClient(
        adapter,
        ClientConfig(timeout_seconds=10, max_attempts=5),
        sleep=lambda s: None,
        rand=lambda: 0.0,
        clock=lambda: now[0],
    )
    request = LLMRequest("t", "v", "s", ({"role": "user", "content": "u"},))
    with pytest.raises(TransientError):
        client.complete(request, deadline=3.0)
    assert now[0] <= 3.0 and adapter.calls == 1


def test_whole_summary_fits_the_page_timeout(app, monkeypatch):
    """First try + feedback retry + transport retries, all slow: total stays under the budget."""
    now = [0.0]
    monkeypatch.setattr("app.modernization.claim_summary.time.monotonic", lambda: now[0])

    class Slow:
        name = "slow"

        def send(self, request, config, timeout=None):
            now[0] += timeout
            raise TransientError("timeout")

    settings = AiSettings(mode="bedrock", timeout_seconds=10)
    model = BedrockModel(
        settings,
        LLMClient(
            Slow(),
            ClientConfig(timeout_seconds=10, max_attempts=2),
            sleep=lambda s: None,
            clock=lambda: now[0],
        ),
    )
    view = summarize_claim(_claim(app), model, DailySpend(cap_usd=1))
    assert view.outcome == "unavailable" and now[0] <= 10.0


# ---- 3. every httpx error and non-2xx reply is handled ----------------------------------------
@pytest.mark.parametrize("exc", [httpx.DecodingError("bad gzip"), httpx.TooManyRedirects("loop")])
def test_other_http_errors_are_permanent_not_a_500(monkeypatch, exc):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)

    def boom(req):
        raise exc

    adapter = BedrockConverseAdapter(httpx.Client(transport=httpx.MockTransport(boom)))
    with pytest.raises(PermanentError):
        adapter.send(LLMRequest("t", "v", "s", ({"role": "user", "content": "u"},)), ClientConfig())


def test_redirect_is_not_treated_as_an_answer(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    adapter = BedrockConverseAdapter(
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(302)))
    )
    with pytest.raises(PermanentError):
        adapter.send(LLMRequest("t", "v", "s", ({"role": "user", "content": "u"},)), ClientConfig())


def test_bedrock_model_turns_permanent_errors_into_unavailable():
    model = BedrockModel(AiSettings(mode="bedrock"))
    model.client = LLMClient(_Raise(PermanentError("DecodingError")), ClientConfig())
    with pytest.raises(ModelUnavailable):
        model.complete({"system": "s", "messages": [{"role": "user", "content": "u"}]})


class _Raise:
    name = "raise"

    def __init__(self, exc):
        self.exc = exc

    def send(self, request, config, timeout=None):
        raise self.exc


# ---- 4. small or bad timeout settings ---------------------------------------------------------
@pytest.mark.parametrize("raw", ["0", "-3", "abc"])
def test_bad_timeout_setting_falls_back_to_default(monkeypatch, raw):
    monkeypatch.setenv("LOSS_DESK_AI_TIMEOUT_SECONDS", raw)
    assert AiSettings.from_env().timeout_seconds == 10.0


@pytest.mark.parametrize("seconds", [0.5, 1.0])
def test_tiny_timeout_never_raises(app, seconds):
    model = BedrockModel(AiSettings(mode="bedrock", timeout_seconds=seconds))
    view = summarize_claim(_claim(app), model, DailySpend(cap_usd=1))
    assert view.outcome == "unavailable"  # no key here; the point is no ValueError / 500


# ---- 5. refusals in their common forms --------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        "I'm sorry, but I can't help with that.",
        "I’m unable to summarize this claim.",
        "I apologize, but I cannot do that.",
        "Unfortunately I can’t provide that.",
        "I can’t help with this.",
    ],
)
def test_common_refusals_are_caught(text):
    assert is_refusal(ModelReply(text, "m", 0.0))


def test_prose_then_json_is_not_a_refusal():
    assert not is_refusal(ModelReply('I can\'t find the time, so: {"a": 1}', "m", 0.0))


def test_refusal_is_not_retried(app):
    model = Scripted("I’m sorry, I can’t do that.", "never")
    view = summarize_claim(_claim(app), model, DailySpend(cap_usd=1))
    assert view.outcome == "held_back" and len(model.requests) == 1


# ---- 6. a failed retry is "held back" and cached -----------------------------------------------
def test_failed_retry_is_held_back_and_cached_even_when_free(app):
    claim = _claim(app)
    cache = SummaryCache()
    model = Scripted("not json", ModelUnavailable("down"))
    model_free = model
    view = summarize_claim(claim, model_free, DailySpend(cap_usd=1), cache)
    assert view.outcome == "held_back"
    again = summarize_claim(claim, Scripted(), DailySpend(cap_usd=1), cache)
    assert again.outcome == "held_back"  # served from cache: Scripted() has no steps to pop


# ---- follow-ups that were cheap to fix ----
def test_client_log_is_switched_on_with_the_summary_log():
    from app.modernization.claim_summary import enable_summary_log

    enable_summary_log()
    assert logging.getLogger("loss_desk.llm").isEnabledFor(logging.INFO)


def test_bad_once_fails_once_per_claim(app):
    from app.modernization.claim_summary import StandInModel

    model = StandInModel("bad_once")
    for number in ("JVM-CL-260014", "JVM-CL-260015"):
        assert summarize_claim(_claim(app, number), model, DailySpend(cap_usd=1)).outcome == "ai"
    assert model.calls == 4


def test_scripted_response_type_still_matches_client():
    assert LLMResponse("t", "m", 1, 1, "end_turn", "id").attempts == 1
