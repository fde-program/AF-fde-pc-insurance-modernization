"""Codex review on #47: a real Bedrock timeout must show T19's timeout reason, not "down"."""

from __future__ import annotations

import httpx
import pytest

from app.modernization.claim_summary import (
    REASON_DOWN,
    REASON_SLOW,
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
