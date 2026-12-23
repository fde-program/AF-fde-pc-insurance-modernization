"""Codex review on #47: a real Bedrock timeout must show T19's timeout reason, not "down"."""

from __future__ import annotations

import httpx
import pytest

from app.modernization.claim_summary import (
    REASON_BUDGET,
    REASON_DOWN,
    REASON_NO_KEY,
    REASON_SETUP,
    REASON_SLOW,
    REASON_TOO_LONG,
    AiSettings,
    BedrockModel,
    ModelUnavailable,
    unavailable_reason,
)
from app.modernization.llm_client import KEY_ENV, BedrockConverseAdapter, ClientConfig, LLMClient

FAKE_KEY = "fake-test-key-not-real-0000"
BUILT = {"system": "s", "messages": [{"role": "user", "content": "u"}]}


def _model(handler) -> BedrockModel:
    model = BedrockModel(AiSettings(mode="bedrock"))
    adapter = BedrockConverseAdapter(httpx.Client(transport=httpx.MockTransport(handler)))
    model.client = LLMClient(adapter, ClientConfig(max_attempts=1), sleep=lambda s: None)
    return model


def _reason(handler) -> str:
    with pytest.raises(ModelUnavailable) as caught:
        _model(handler).complete(BUILT)
    return unavailable_reason(caught.value)


def test_real_adapter_timeout_says_it_did_not_answer_in_time(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)

    def timeout(request):
        raise httpx.ReadTimeout("slow", request=request)

    assert _reason(timeout) == REASON_SLOW


def test_dropped_connection_still_says_down(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)

    def dropped(request):
        raise httpx.ConnectError("refused", request=request)

    assert _reason(dropped) == REASON_DOWN


def test_server_error_still_says_down(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    assert _reason(lambda r: httpx.Response(503)) == REASON_DOWN


# ---- Week 3 review: every real-path error gets the right T19 reason ------------------------


def test_rate_limit_and_server_errors_say_down(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    assert _reason(lambda r: httpx.Response(429)) == REASON_DOWN
    assert _reason(lambda r: httpx.Response(500)) == REASON_DOWN


def test_reply_that_is_not_json_says_down(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    assert _reason(lambda r: httpx.Response(200, text="<html>")) == REASON_DOWN


def test_missing_key_on_the_real_path_says_no_key(monkeypatch):
    monkeypatch.delenv(KEY_ENV, raising=False)
    assert _reason(lambda r: httpx.Response(200, json={})) == REASON_NO_KEY


def test_prompt_too_long_for_the_model_is_not_called_a_budget_problem(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    model = _model(lambda r: httpx.Response(200, json={}))
    model.client.config = ClientConfig(max_attempts=1, context_window_tokens=10)
    with pytest.raises(ModelUnavailable) as caught:
        model.complete(BUILT)
    assert unavailable_reason(caught.value) == REASON_TOO_LONG != REASON_BUDGET


def test_model_without_a_price_is_a_setup_problem_not_a_missing_key(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    model = BedrockModel(AiSettings(mode="bedrock", model_id="unknown-model-without-price"))
    with pytest.raises(ModelUnavailable) as caught:
        model.complete(BUILT)
    assert unavailable_reason(caught.value) == REASON_SETUP != REASON_NO_KEY
