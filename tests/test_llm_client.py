"""Day 5: the LLM API client, tested on the unhappy path with fakes (no network, no tokens)."""

from __future__ import annotations

import json
import logging

import httpx
import pytest

from app.modernization import prompt_library
from app.modernization.claim_summary import AiSettings, BedrockModel, ModelUnavailable
from app.modernization.evidence_prompt import PROMPT_VERSION
from app.modernization.llm_client import (
    KEY_ENV,
    BedrockConverseAdapter,
    BudgetExceeded,
    ClientConfig,
    ConfigError,
    LLMClient,
    LLMRequest,
    LLMResponse,
    PermanentError,
    TransientError,
    check_at_boot,
    redact,
)

FAKE_KEY = "fake-test-key-not-real-0000"


def _request(text: str = "hello", **kw) -> LLMRequest:
    return LLMRequest(
        feature="test",
        prompt_version="t/v1",
        system="sys",
        messages=({"role": "user", "content": text},),
        **kw,
    )


class ScriptedAdapter:
    """Raises or answers in order, like a flaky provider."""

    name = "scripted"

    def __init__(self, *steps):
        self.steps = list(steps)
        self.calls = 0

    def send(self, request, config):
        self.calls += 1
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return LLMResponse(step, config.model_id, 10, 5, "end_turn", request.request_id)


def _client(adapter, **cfg):
    waits: list[float] = []
    client = LLMClient(adapter, ClientConfig(**cfg), sleep=waits.append, rand=lambda: 1.0)
    return client, waits


# ---- config ---------------------------------------------------------------------------------
def test_missing_key_is_reported_at_boot():
    assert check_at_boot("bedrock")
    assert check_at_boot("off") == []
    assert check_at_boot("standin") == []
    assert check_at_boot("bedrok")  # typo is called out too


def test_key_present_passes_boot_check(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    assert check_at_boot("bedrock") == []


def test_app_logs_missing_key_at_startup(monkeypatch, tmp_path, caplog):
    from app.config import Settings
    from app.main import create_app

    monkeypatch.setenv("LOSS_DESK_AI", "bedrock")
    with caplog.at_level(logging.ERROR, logger="loss_desk.ai"):
        create_app(Settings(database_path=tmp_path / "t.db", seed_on_start=False))
    assert any("ai_config" in r.getMessage() for r in caplog.records)


def test_adapter_without_key_raises_config_error():
    with pytest.raises(ConfigError):
        BedrockConverseAdapter().send(_request(), ClientConfig())


# ---- transport --------------------------------------------------------------------------------
def test_transient_errors_are_retried_with_capped_backoff():
    adapter = ScriptedAdapter(TransientError("http 429"), TransientError("http 503"), "ok")
    client, waits = _client(
        adapter, max_attempts=3, base_backoff_seconds=1, max_backoff_seconds=1.5
    )
    result = client.complete(_request())
    assert result.outcome == "ok" and result.response.attempts == 3
    assert waits == [1.0, 1.5]  # 1 * 2**0, then capped at 1.5


def test_retries_are_bounded():
    adapter = ScriptedAdapter(*[TransientError("http 500")] * 5)
    client, waits = _client(adapter, max_attempts=3)
    with pytest.raises(TransientError):
        client.complete(_request())
    assert adapter.calls == 3 and len(waits) == 2


def test_permanent_errors_are_not_retried():
    adapter = ScriptedAdapter(PermanentError("http 400"), "never")
    client, waits = _client(adapter)
    with pytest.raises(PermanentError):
        client.complete(_request())
    assert adapter.calls == 1 and waits == []


def test_jitter_spreads_the_wait():
    client = LLMClient(ScriptedAdapter(), ClientConfig(base_backoff_seconds=2), rand=lambda: 0.25)
    assert client.backoff(1) == 0.5
    assert client.backoff(3) == 2.0  # 0.25 * min(8, 2 * 4)


def _bedrock(handler):
    return BedrockConverseAdapter(httpx.Client(transport=httpx.MockTransport(handler)))


@pytest.mark.parametrize(
    ("status", "error"), [(429, TransientError), (503, TransientError), (403, PermanentError)]
)
def test_bedrock_status_codes_map_to_retry_rules(monkeypatch, status, error):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    adapter = _bedrock(lambda req: httpx.Response(status))
    with pytest.raises(error):
        adapter.send(_request(), ClientConfig())


def test_bedrock_timeout_is_transient(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)

    def slow(req):
        raise httpx.ReadTimeout("slow", request=req)

    with pytest.raises(TransientError):
        _bedrock(slow).send(_request(), ClientConfig())


def test_bedrock_reply_is_parsed_and_the_key_goes_only_in_the_header(monkeypatch):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    seen = {}

    def ok(req):
        seen["auth"] = req.headers["authorization"]
        seen["body"] = req.content.decode()
        return httpx.Response(
            200,
            json={
                "output": {"message": {"content": [{"reasoningContent": {}}, {"text": "hi"}]}},
                "usage": {"inputTokens": 7, "outputTokens": 2},
                "stopReason": "end_turn",
            },
        )

    reply = _bedrock(ok).send(_request(), ClientConfig(timeout_seconds=3))
    assert (reply.text, reply.input_tokens, reply.output_tokens) == ("hi", 7, 2)
    assert seen["auth"] == f"Bearer {FAKE_KEY}"
    assert FAKE_KEY not in seen["body"]
    assert json.loads(seen["body"])["inferenceConfig"]["maxTokens"] == 1200


# ---- request builder ----------------------------------------------------------------------
def test_prompt_that_leaves_no_room_for_the_answer_is_refused_before_sending():
    adapter = ScriptedAdapter("never")
    client, _ = _client(adapter, context_window_tokens=1000, max_output_tokens=600)
    with pytest.raises(BudgetExceeded):
        client.complete(_request("x" * 2000))  # ~500 tokens + 600 reserved > 1000
    assert adapter.calls == 0


# ---- validator --------------------------------------------------------------------------------
def test_invalid_output_is_flagged_not_passed_on_silently():
    client, _ = _client(ScriptedAdapter("not json"))
    result = client.complete(_request(), validate=lambda r: [] if r.text.startswith("{") else ["x"])
    assert result.outcome == "invalid" and result.problems == ("x",)


# ---- logger -----------------------------------------------------------------------------------
def test_log_line_has_shapes_only(monkeypatch, caplog):
    monkeypatch.setenv(KEY_ENV, FAKE_KEY)
    private_prompt = "Claimant Jane Roe, 12 Elm St, back injury"
    client, _ = _client(ScriptedAdapter("the answer text"))
    with caplog.at_level(logging.INFO, logger="loss_desk.llm"):
        client.complete(_request(private_prompt))
    line = caplog.records[-1].getMessage()
    assert line.startswith("llm_call id=") and "in=10 out=5" in line and "outcome=ok" in line
    for leak in (private_prompt, "Jane", "the answer text", FAKE_KEY):
        assert leak not in line


def test_redact_strips_bearer_tokens():
    assert "abc123" not in redact("401 for Bearer abc123")


# ---- wired into the summary -----------------------------------------------------------------
def test_summary_model_goes_through_the_client_and_maps_failures():
    model = BedrockModel(AiSettings(mode="bedrock"))
    model.client = LLMClient(
        ScriptedAdapter(TransientError("http 503")), ClientConfig(max_attempts=1)
    )
    with pytest.raises(ModelUnavailable):
        model.complete({"system": "s", "messages": [{"role": "user", "content": "u"}]})


def test_summary_model_cost_comes_from_token_usage():
    model = BedrockModel(AiSettings(mode="bedrock"))
    model.client, _ = _client(ScriptedAdapter("{}"))
    reply = model.complete({"system": "s", "messages": [{"role": "user", "content": "u"}]})
    assert reply.cost_usd == pytest.approx((10 * 0.06 + 5 * 0.24) / 1_000_000)


# ---- prompt library ---------------------------------------------------------------------------
def test_live_prompt_text_matches_its_pinned_version():
    entry = prompt_library.live_entry(PROMPT_VERSION)
    assert prompt_library.current_fingerprint() == entry.fingerprint, (
        "The evidence-summary prompt changed: bump PROMPT_VERSION, add a schema/entry, "
        "and log the change and eval results in prompts/README.md"
    )


def test_every_library_entry_has_its_schema_file():
    from app.config import PROJECT_ROOT

    for entry in prompt_library.LIBRARY.values():
        assert (PROJECT_ROOT / entry.schema_file).exists()


def test_summary_worst_case_wait_fits_the_page_timeout():
    settings = AiSettings(mode="bedrock", timeout_seconds=10)
    cfg = BedrockModel(settings).client.config
    worst = cfg.max_attempts * cfg.timeout_seconds + cfg.max_backoff_seconds
    assert worst <= settings.timeout_seconds
