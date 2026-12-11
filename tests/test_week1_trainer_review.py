"""Fixes from the trainer's review of the Week 1 PR (#15)."""

from __future__ import annotations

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
    assert not hasattr(ask_claim, "DEFAULT_MODEL") or ask_claim.DEFAULT_MODEL is DEFAULT_MODEL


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
