"""The LLM API client: the one seam that talks to a model (Week 1 Day 5).

Every model call in the app goes through ``LLMClient.complete``. Layers, in order:

1. Config (``ClientConfig``): model id, timeout, max tokens and attempts, loaded once at boot.
   ``check_at_boot`` says loudly when the AI is on but the key is missing.
2. Model adapter (``ModelAdapter``): turns our request into one provider's wire format and back.
   ``BedrockConverseAdapter`` is the real one; tests pass a fake. Swapping provider = one class.
3. Request builder (``fit_budget``): estimates input tokens and refuses a prompt that would not
   leave room for the answer, before anything is sent.
4. Resilient transport (``LLMClient._send``): timeout on every call; retries only transient
   failures (429, 5xx, timeouts, dropped connections) with capped exponential backoff and full
   jitter; never retries other 4xx.
5. Validator: the caller passes ``validate``; output is untrusted until it returns no problems.
   Retrying invalid output is the caller's job (``claim_summary`` does one bounded retry), so
   the two retry loops never stack.
6. Logger: one line per call with request id, model, tokens, ms, attempts and outcome. Never
   the prompt, the answer, or the key.
"""

from __future__ import annotations

import base64
import logging
import math
import os
import random
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

LOG = logging.getLogger("loss_desk.llm")
KEY_ENV = "AWS_BEARER_TOKEN_BEDROCK"  # name only; the value is read at call time, never stored
GATEWAY_ENV = "FDE_GATEWAY_BASE_URL"  # when set, calls go through the program gateway
GATEWAY_KEY_ENV = "FDE_GATEWAY_KEY"  # the gateway's Anthropic route (storm photos); name only
ANTHROPIC_PHOTO_MODEL = "claude-haiku-5-5"  # the storm photo look (T30)
# The gateway key reaches Claude Haiku 5.5 and Claude Sonnet 5.6 only (Week 4 Day 3 lesson).
ANTHROPIC_SECOND_LOOK_MODEL = "claude-sonnet-5-6"  # when the first look isn't sure (T30)
NOVA_LITE = "us.amazon.nova-lite-v1:0"
DEFAULT_MODEL = NOVA_LITE  # the one place the default model is named
# USD per million tokens (input, output), per model. A model that isn't listed has no price, so
# the app won't call it: a wrong price would misreport spend against the daily cap.
MODEL_PRICES: dict[str, tuple[float, float]] = {
    NOVA_LITE: (0.06, 0.24),  # Nova Lite list price; check before any real spend
    "claude-haiku-5-5": (0.10, 0.50),
    # Working assumption until the gateway lists it: priced as Sonnet 5.5. The real run measures
    # the tokens; the dollars follow this line.
    "claude-sonnet-5-6": (2.00, 10.00),  # Anthropic list price, prompts up to 100K tokens
}
TRANSIENT_STATUS = frozenset({408, 429, 500, 502, 503, 504, 529})
MIN_TRY_SECONDS = 0.5  # never start a model call with less time than this
CHARS_PER_TOKEN = 4  # rough English estimate; the provider's usage numbers are the truth


class ClientError(Exception):
    """Base for client failures. Messages never hold prompt text or secrets."""


class ConfigError(ClientError):
    pass


class BudgetExceeded(ClientError):
    pass


class TransientError(ClientError):
    """Worth retrying: rate limit, server error, timeout or dropped connection."""


class TimedOut(TransientError):
    """The service didn't answer in time (or no time was left before the deadline)."""


class PermanentError(ClientError):
    """Not worth retrying: bad request, auth, not found."""


class RejectedReply(PermanentError):
    """Bedrock answered (HTTP 2xx, so the call is billed) but we can't use the reply.

    Carries whatever token counts the reply had (None where missing or junk), so the caller
    can still charge the call to the daily cap instead of treating it as free.
    """

    def __init__(self, reason: str, input_tokens: int | None, output_tokens: int | None):
        super().__init__(reason)
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


# ---- 1. Config ----------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ClientConfig:
    model_id: str = DEFAULT_MODEL
    region: str = "us-east-1"
    timeout_seconds: float = 10.0
    max_output_tokens: int = 1200
    context_window_tokens: int = 300_000
    max_attempts: int = 3  # transport tries per call, the first one included
    base_backoff_seconds: float = 0.5
    max_backoff_seconds: float = 8.0
    # No from_env here on purpose: the app builds this from AiSettings, which owns env parsing
    # and the page deadline, so there is one place that reads the settings.


def model_prices(model_id: str) -> tuple[float, float] | None:
    """(input, output) USD per million tokens for this model, or None if we have no price."""
    return MODEL_PRICES.get(model_id)


def check_at_boot(mode: str, model_id: str = DEFAULT_MODEL) -> list[str]:
    """Every problem with the AI setup, found at startup instead of on the first request."""
    if mode not in ("off", "bedrock", "standin", "anthropic"):
        return [f"LOSS_DESK_AI={mode!r} is not off, bedrock, standin or anthropic; AI stays off"]
    problems = []
    if mode == "anthropic":  # storm photos only (T30); claim summaries stay off in this mode
        for name in (GATEWAY_ENV, GATEWAY_KEY_ENV):
            if not os.environ.get(name):
                problems.append(
                    f"LOSS_DESK_AI=anthropic but {name} is not set; storm photos go to a person"
                )
        for photo_model in (ANTHROPIC_PHOTO_MODEL, ANTHROPIC_SECOND_LOOK_MODEL):
            if model_prices(photo_model) is None:
                problems.append(f"{photo_model!r} has no price in MODEL_PRICES")
    if mode == "bedrock" and not os.environ.get(KEY_ENV):
        problems.append(
            f"LOSS_DESK_AI=bedrock but {KEY_ENV} is not set; summaries will be unavailable"
        )
    if mode == "bedrock" and model_prices(model_id) is None:
        problems.append(
            f"BEDROCK_MODEL_ID={model_id!r} has no price in MODEL_PRICES; "
            "summaries will be unavailable"
        )
    return problems


# ---- 2. Model adapter ---------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class LLMRequest:
    feature: str
    prompt_version: str
    system: str
    messages: tuple[dict[str, str], ...]
    max_output_tokens: int | None = None
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    # (media type, bytes) pairs added to the last user message, e.g. a masked storm photo.
    images: tuple[tuple[str, bytes], ...] = ()


@dataclass(frozen=True, slots=True)
class LLMResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    stop_reason: str
    request_id: str
    attempts: int = 1


class ModelAdapter(Protocol):
    name: str

    def send(
        self, request: LLMRequest, config: ClientConfig, timeout: float | None = None
    ) -> LLMResponse: ...


class BedrockConverseAdapter:
    """Amazon Bedrock Converse over HTTPS with a bearer key read from the environment."""

    def __init__(self, http: httpx.Client | None = None) -> None:
        self.http = http
        self.name = "bedrock-converse"

    def send(
        self, request: LLMRequest, config: ClientConfig, timeout: float | None = None
    ) -> LLMResponse:
        token = os.environ.get(KEY_ENV)
        if not token:
            raise ConfigError("no model key configured")
        messages = [
            {"role": m["role"], "content": [{"text": m["content"]}]} for m in request.messages
        ]
        if request.images and messages:
            messages[-1]["content"] += [image_block(t, data) for t, data in request.images]
        body = {
            "system": [{"text": request.system}],
            "messages": messages,
            "inferenceConfig": {
                "temperature": 0,
                "maxTokens": request.max_output_tokens or config.max_output_tokens,
            },
        }
        gateway = os.environ.get(GATEWAY_ENV, "").rstrip("/")
        if gateway:  # the FDE gateway serves Bedrock under /bedrock, as the other model paths use
            url = f"{gateway}/bedrock/model/{config.model_id}/converse"
        else:
            url = (
                f"https://bedrock-runtime.{config.region}.amazonaws.com"
                f"/model/{config.model_id}/converse"
            )
        post = self.http.post if self.http is not None else httpx.post
        try:
            response = post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {token}"},
                timeout=timeout if timeout is not None else config.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise TimedOut(type(exc).__name__) from None
        except httpx.TransportError as exc:
            raise TransientError(type(exc).__name__) from None
        except httpx.HTTPError as exc:  # decoding errors, too many redirects, anything else
            raise PermanentError(type(exc).__name__) from None
        if response.status_code in TRANSIENT_STATUS:
            raise TransientError(f"http {response.status_code}")
        if not 200 <= response.status_code < 300:  # 3xx is not an answer either
            raise PermanentError(f"http {response.status_code}")
        try:
            data = response.json()
        except ValueError:
            raise TransientError("response was not JSON") from None
        return parse_converse(data, config.model_id, request.request_id)


IMAGE_FORMATS = {"image/jpeg": "jpeg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
IMAGE_TOKENS = 1_600  # rough per-image input estimate; the reply's usage numbers are the truth


def image_block(media_type: str, data: bytes) -> dict[str, Any]:
    """A Converse image content block (bytes base64-encoded for the JSON body)."""
    fmt = IMAGE_FORMATS.get(media_type)
    if fmt is None:
        raise PermanentError(f"image type {media_type!r} is not supported")
    return {"image": {"format": fmt, "source": {"bytes": base64.b64encode(data).decode()}}}


def _obj(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _count(value: Any) -> int | None:
    """A token count from the reply, or None if it's missing, null, zero, negative or junk."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float):  # 12.0 is fine; 12.7, NaN and inf are not real counts
        if not (math.isfinite(value) and value.is_integer()):
            return None
        value = int(value)
    if not isinstance(value, int) or value < 1:  # we always send text and got text back
        return None
    return value


def parse_converse(data: Any, model_id: str, request_id: str) -> LLMResponse:
    """Read a Converse reply that is valid JSON but may have nulls or odd shapes anywhere.

    A reply with no text, or without real token counts, raises RejectedReply: we never show an
    empty summary, and the caller still charges the call (it was billed) to the daily cap.
    """
    message = _obj(_obj(_obj(data).get("output")).get("message"))
    blocks = message.get("content")
    texts = [
        b["text"]
        for b in (blocks if isinstance(blocks, list) else [])
        if isinstance(b, dict) and isinstance(b.get("text"), str)
    ]
    usage = _obj(_obj(data).get("usage"))
    tokens_in, tokens_out = _count(usage.get("inputTokens")), _count(usage.get("outputTokens"))
    if not texts:
        raise RejectedReply("response had no text content", tokens_in, tokens_out)
    if tokens_in is None or tokens_out is None:
        raise RejectedReply("response had no usable token counts", tokens_in, tokens_out)
    return LLMResponse(
        text="".join(texts),
        model=model_id,
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        stop_reason=str(_obj(data).get("stopReason") or "end_turn"),
        request_id=request_id,
    )


# ---- 3. Request builder -------------------------------------------------------------------
def estimate_tokens(text: str) -> int:
    return max(1, len(text) // CHARS_PER_TOKEN)


def estimate_input_tokens(request: LLMRequest) -> int:
    return (
        estimate_tokens(request.system)
        + sum(estimate_tokens(m["content"]) for m in request.messages)
        + IMAGE_TOKENS * len(request.images)
    )


def billable_tokens(
    exc: RejectedReply, request: LLMRequest, config: ClientConfig
) -> tuple[int, int]:
    """Tokens to charge for a rejected reply: its own counts where real, else a safe estimate.

    Input falls back to an estimate from the request size; output to the full max_output_tokens,
    so a guess errs on the side of counting too much, never too little.
    """
    tokens_in = exc.input_tokens if exc.input_tokens is not None else estimate_input_tokens(request)
    tokens_out = (
        exc.output_tokens
        if exc.output_tokens is not None
        else request.max_output_tokens or config.max_output_tokens
    )
    return tokens_in, tokens_out


def fit_budget(request: LLMRequest, config: ClientConfig) -> int:
    """Estimated input tokens; raises if the answer would not have its reserved room."""
    used = estimate_input_tokens(request)
    reserve = request.max_output_tokens or config.max_output_tokens
    if used + reserve > config.context_window_tokens:
        raise BudgetExceeded(f"about {used} input tokens + {reserve} reserved > window")
    return used


# ---- 6. Logger (shapes, never contents) ---------------------------------------------------
SECRETISH = re.compile(r"(Bearer\s+\S+|ABSK[A-Za-z0-9+/=]{8,}|AKIA[0-9A-Z]{16})")


def redact(text: str) -> str:
    return SECRETISH.sub("[redacted]", text)


# ---- 4 + 5. The client: transport and validation ------------------------------------------
@dataclass(frozen=True, slots=True)
class ClientResult:
    response: LLMResponse | None
    problems: tuple[str, ...] = ()
    outcome: str = "ok"  # ok | invalid | failed


class LLMClient:
    def __init__(
        self,
        adapter: ModelAdapter,
        config: ClientConfig | None = None,
        *,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.adapter = adapter
        self._clock = clock
        self.config = config or ClientConfig()
        self._sleep = sleep
        self._rand = rand

    def backoff(self, attempt: int) -> float:
        """Full jitter: a random wait between 0 and min(cap, base * 2**(attempt - 1))."""
        ceiling = min(
            self.config.max_backoff_seconds, self.config.base_backoff_seconds * 2 ** (attempt - 1)
        )
        return ceiling * self._rand()

    def _send(self, request: LLMRequest, deadline: float | None) -> LLMResponse:
        """Retry transient errors only. With a deadline, every try and wait fits inside it."""
        last: ClientError | None = None
        for attempt in range(1, self.config.max_attempts + 1):
            timeout = self.config.timeout_seconds
            if deadline is not None:
                timeout = min(timeout, deadline - self._clock())
                if timeout < MIN_TRY_SECONDS:
                    raise last or TimedOut("no time left before the deadline")
            try:
                reply = self.adapter.send(request, self.config, timeout)
                return LLMResponse(**{**_fields(reply), "attempts": attempt})
            except TransientError as exc:
                last = exc
                if attempt < self.config.max_attempts:
                    wait = self.backoff(attempt)
                    if deadline is not None and self._clock() + wait + MIN_TRY_SECONDS > deadline:
                        break
                    self._sleep(wait)
        raise last or TransientError("no attempts")

    def complete(
        self,
        request: LLMRequest,
        validate: Callable[[LLMResponse], list[str]] | None = None,
        deadline: float | None = None,
    ) -> ClientResult:
        started = time.monotonic()
        est = 0
        try:
            est = fit_budget(request, self.config)
            response = self._send(request, deadline)
        except ClientError as exc:
            self._log(request, None, started, "failed", est, type(exc).__name__)
            raise
        problems = tuple(validate(response)) if validate else ()
        outcome = "invalid" if problems else "ok"
        self._log(request, response, started, outcome, est, "")
        return ClientResult(response, problems, outcome)

    def _log(self, request, response, started, outcome, est, error) -> None:
        LOG.info(
            "llm_call id=%s feature=%s prompt=%s model=%s in=%d out=%d est_in=%d ms=%d "
            "attempts=%d outcome=%s error=%s",
            request.request_id,
            request.feature,
            request.prompt_version,
            self.config.model_id,
            response.input_tokens if response else 0,
            response.output_tokens if response else 0,
            est,
            int((time.monotonic() - started) * 1000),
            response.attempts if response else 0,
            outcome,
            redact(error),
        )


def _fields(reply: LLMResponse) -> dict[str, Any]:
    return {
        "text": reply.text,
        "model": reply.model,
        "input_tokens": reply.input_tokens,
        "output_tokens": reply.output_tokens,
        "stop_reason": reply.stop_reason,
        "request_id": reply.request_id,
    }
