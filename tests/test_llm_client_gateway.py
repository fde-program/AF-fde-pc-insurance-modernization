"""The LLM client goes through the FDE gateway when FDE_GATEWAY_BASE_URL is set (no network)."""

from __future__ import annotations

import httpx

from app.modernization.llm_client import (
    GATEWAY_ENV,
    KEY_ENV,
    BedrockConverseAdapter,
    ClientConfig,
    LLMRequest,
)

FAKE_KEY = "fake-test-key-not-real-0000"


def _request() -> LLMRequest:
    return LLMRequest(
        feature="test",
        prompt_version="t/v1",
        system="sys",
        messages=({"role": "user", "content": "hello"},),
    )


def _send(monkeypatch, gateway: str | None) -> str:
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    if gateway is None:
        monkeypatch.delenv(GATEWAY_ENV, raising=False)
    else:
        monkeypatch.setenv(GATEWAY_ENV, gateway)
    seen = {}

    def ok(req):
        seen["url"] = str(req.url)
        return httpx.Response(
            200,
            json={
                "output": {"message": {"content": [{"text": "hi"}]}},
                "usage": {"inputTokens": 1, "outputTokens": 1},
                "stopReason": "end_turn",
            },
        )

    adapter = BedrockConverseAdapter(httpx.Client(transport=httpx.MockTransport(ok)))
    adapter.send(_request(), ClientConfig(timeout_seconds=3))
    return seen["url"]


def test_gateway_set_sends_through_the_gateway(monkeypatch):
    url = _send(monkeypatch, "https://gateway.example.test/")
    assert url.startswith("https://gateway.example.test/bedrock/model/")
    assert url.endswith("/converse")
    assert "amazonaws.com" not in url


def test_no_gateway_goes_to_bedrock_direct(monkeypatch):
    url = _send(monkeypatch, None)
    assert url.startswith("https://bedrock-runtime.")
    assert ".amazonaws.com/model/" in url
