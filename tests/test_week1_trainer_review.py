"""Fixes from the trainer's review of the Week 1 PR (#15)."""

from __future__ import annotations

import httpx
import pytest

from app.modernization import claim_summary, llm_client
from app.modernization.claim_summary import AiSettings, BedrockModel, ModelUnavailable
from app.modernization.llm_client import (
    DEFAULT_MODEL,
    KEY_ENV,
    MODEL_PRICES,
    BedrockConverseAdapter,
    ClientConfig,
    LLMClient,
    LLMRequest,
    LLMResponse,
    PermanentError,
    check_at_boot,
    parse_converse,
)


def _request() -> LLMRequest:
    return LLMRequest(
        feature="t", prompt_version="v", system="s", messages=({"role": "user", "content": "hi"},)
    )


# ---- 1. valid JSON with nulls or odd shapes ---------------------------------------------------
@pytest.mark.parametrize(
    "usage",
    [
        None,
        {},
        {"inputTokens": None, "outputTokens": None},
        {"inputTokens": 10, "outputTokens": None},
        {"inputTokens": "x", "outputTokens": 5},
        {"inputTokens": -1, "outputTokens": 5},
        {"inputTokens": 0, "outputTokens": 5},
        {"inputTokens": 10, "outputTokens": 0},
        {"inputTokens": True, "outputTokens": 5},
        {"inputTokens": 12.7, "outputTokens": 5},
        {"inputTokens": float("nan"), "outputTokens": 5},
        {"inputTokens": float("inf"), "outputTokens": 5},
        [],
        "junk",
    ],
)
def test_missing_or_bad_usage_is_rejected_not_counted_as_free(usage):
    data = {"output": {"message": {"content": [{"text": "ok"}]}}, "usage": usage}
    with pytest.raises(PermanentError):
        parse_converse(data, DEFAULT_MODEL, "r1")


def test_whole_number_float_count_is_kept():
    data = {
        "output": {"message": {"content": [{"text": "ok"}]}},
        "usage": {"inputTokens": 12.0, "outputTokens": 3},
    }
    assert parse_converse(data, DEFAULT_MODEL, "r1").input_tokens == 12


def test_good_usage_is_kept():
    data = {
        "output": {"message": {"content": [{"text": "ok"}]}},
        "usage": {"inputTokens": 12, "outputTokens": 3},
    }
    response = parse_converse(data, DEFAULT_MODEL, "r1")
    assert (response.text, response.input_tokens, response.output_tokens) == ("ok", 12, 3)


def test_null_stop_reason_defaults():
    data = {
        "output": {"message": {"content": [{"text": "ok"}]}},
        "usage": {"inputTokens": 1, "outputTokens": 1},
        "stopReason": None,
    }
    assert parse_converse(data, DEFAULT_MODEL, "r1").stop_reason == "end_turn"


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        {"output": None},
        {"output": {"message": None}},
        {"output": {"message": {"content": None}}},
        {"output": {"message": {"content": [None, {"text": None}, "x"]}}},
        {"output": {"message": {"content": []}}},
    ],
)
def test_reply_without_text_is_an_error_not_a_crash(data):
    with pytest.raises(PermanentError):
        parse_converse(data, DEFAULT_MODEL, "r1")


def test_adapter_handles_null_output_from_http(monkeypatch):
    monkeypatch.setenv(KEY_ENV, "test-key-not-real")

    class Reply:
        status_code = 200

        @staticmethod
        def json():
            return {"output": None, "usage": None}

    class Http:
        @staticmethod
        def post(*args, **kwargs):
            return Reply()

    with pytest.raises(PermanentError):
        BedrockConverseAdapter(http=Http()).send(_request(), ClientConfig())


# ---- 2. one model constant --------------------------------------------------------------------
def test_one_default_model_everywhere():
    import scripts.ask_claim as ask_claim

    assert AiSettings().model_id == DEFAULT_MODEL == ClientConfig().model_id
    assert not hasattr(claim_summary, "NOVA_LITE")
    assert not hasattr(ask_claim, "DEFAULT_MODEL") or ask_claim.DEFAULT_MODEL == DEFAULT_MODEL


# ---- 3. price follows the model ---------------------------------------------------------------
class _Client:
    def __init__(self, tokens_in: int, tokens_out: int) -> None:
        self.tokens = (tokens_in, tokens_out)
        self.calls = 0

    def complete(self, request, deadline=None):
        self.calls += 1
        response = LLMResponse("{}", "m", self.tokens[0], self.tokens[1], "end_turn", "r")
        return llm_client.ClientResult(response, (), "ok")


_BUILT = {"system": "s", "messages": [{"role": "user", "content": "u"}], "prompt_version": "v"}


def test_cost_uses_the_price_of_the_chosen_model(monkeypatch):
    monkeypatch.setitem(MODEL_PRICES, "pricier-model", (3.0, 15.0))
    client = _Client(1_000_000, 1_000_000)
    cheap = BedrockModel(AiSettings(mode="bedrock"), client=client).complete(_BUILT)
    dear = BedrockModel(AiSettings(mode="bedrock", model_id="pricier-model"), client=client)
    assert cheap.cost_usd == pytest.approx(sum(MODEL_PRICES[DEFAULT_MODEL]))
    assert dear.complete(_BUILT).cost_usd == pytest.approx(18.0)


def test_unknown_model_is_never_called_and_is_flagged_at_boot(monkeypatch):
    monkeypatch.setenv(KEY_ENV, "test-key-not-real")
    client = _Client(1, 1)
    model = BedrockModel(AiSettings(mode="bedrock", model_id="no-price-model"), client=client)
    with pytest.raises(ModelUnavailable):
        model.complete(_BUILT)
    assert client.calls == 0
    assert check_at_boot("bedrock", "no-price-model")
    assert check_at_boot("bedrock", DEFAULT_MODEL) == []


# ---- 4. ask_claim uses the shared client ------------------------------------------------------
def test_ask_claim_goes_through_the_shared_client(monkeypatch):
    import scripts.ask_claim as ask_claim

    monkeypatch.setattr(ask_claim, "_load_dotenv", lambda: None)  # never read a real .env
    monkeypatch.setenv(KEY_ENV, "test-key-not-real")
    sent = []

    class Adapter:
        def send(self, request, config, timeout=None):
            sent.append((request.feature, config.model_id))
            return LLMResponse("answer", config.model_id, 1, 1, "end_turn", request.request_id)

    client = LLMClient(Adapter(), ClientConfig(), sleep=lambda s: None)
    assert ask_claim.call_bedrock(_BUILT, client=client) == "answer"
    assert sent == [("ask_claim", DEFAULT_MODEL)]


# ---- a billed reply we reject still counts toward the daily cap -------------------------------
class _HttpReply:
    status_code = 200

    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


class _Http:
    def __init__(self, data):
        self.data = data
        self.calls = 0

    def post(self, *args, **kwargs):
        self.calls += 1
        return _HttpReply(self.data)


def _bedrock(data) -> tuple[BedrockModel, _Http]:
    http = _Http(data)
    client = LLMClient(BedrockConverseAdapter(http=http), ClientConfig(), sleep=lambda s: None)
    return BedrockModel(AiSettings(mode="bedrock"), client=client), http


def test_rejected_reply_with_real_counts_charges_those_counts(monkeypatch, app):
    monkeypatch.setenv(KEY_ENV, "test-key-not-real")
    model, http = _bedrock(
        {"output": {"message": {"content": []}}, "usage": {"inputTokens": 1000, "outputTokens": 50}}
    )
    spend = claim_summary.DailySpend(cap_usd=100)
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    view = claim_summary.summarize_claim(claim, model, spend)
    price_in, price_out = MODEL_PRICES[DEFAULT_MODEL]
    assert view.outcome == "unavailable" and http.calls == 1
    assert spend.spent_usd == pytest.approx((1000 * price_in + 50 * price_out) / 1_000_000)


def test_rejected_reply_with_no_counts_charges_a_safe_estimate(monkeypatch, app):
    monkeypatch.setenv(KEY_ENV, "test-key-not-real")
    model, _ = _bedrock({"output": {"message": {"content": [{"text": "ok"}]}}, "usage": None})
    spend = claim_summary.DailySpend(cap_usd=100)
    claim = app.state.repositories.get_claim("JVM-CL-260014")
    claim_summary.summarize_claim(claim, model, spend)
    price_in, price_out = MODEL_PRICES[DEFAULT_MODEL]
    # at least the full output allowance is charged, plus some input
    assert spend.spent_usd > ClientConfig().max_output_tokens * price_out / 1_000_000


def test_failed_call_without_a_reply_costs_nothing(monkeypatch, app):
    monkeypatch.setenv(KEY_ENV, "test-key-not-real")

    class Down:
        def post(self, *args, **kwargs):
            raise httpx.ConnectError("down")

    client = LLMClient(BedrockConverseAdapter(http=Down()), ClientConfig(), sleep=lambda s: None)
    model = BedrockModel(AiSettings(mode="bedrock"), client=client)
    spend = claim_summary.DailySpend(cap_usd=100)
    claim_summary.summarize_claim(app.state.repositories.get_claim("JVM-CL-260014"), model, spend)
    assert spend.spent_usd == 0


# ---- boot check lists every problem -----------------------------------------------------------
def test_boot_check_reports_missing_key_and_missing_price_together(monkeypatch):
    monkeypatch.delenv(KEY_ENV, raising=False)
    problems = check_at_boot("bedrock", "no-price-model")
    assert len(problems) == 2
    assert any(KEY_ENV in p for p in problems) and any("MODEL_PRICES" in p for p in problems)
