"""T30 (Bea, 28 Dec): the photo look through the FDE gateway's Anthropic route. A stand-in client
records each request, so these tests make no real call and need no key."""

from __future__ import annotations

import base64
import io
import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from PIL import Image

from app.storm_pipeline import config, photo_look
from app.storm_pipeline.photo_look import (
    AnthropicPhotoModel,
    PhotoModelError,
    TransientModelError,
    shrink,
)

LABELS = {
    "view": "shows_reported_damage",
    "long_standing_signs": "no",
    "stories": "two_or_more",
    "wall": "siding",
    "confidence": "high",
}


def _jpeg(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (120, 130, 140)).save(out, format="JPEG")
    return out.getvalue()


class FakeMessages:
    def __init__(self, reply: str = json.dumps(LABELS), error: Exception | None = None):
        self.calls: list[dict] = []
        self.reply, self.error = reply, error

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=self.reply)],
            usage=SimpleNamespace(input_tokens=1310, output_tokens=40),
        )


def _model(**kw) -> tuple[AnthropicPhotoModel, FakeMessages]:
    messages = FakeMessages(**kw)
    return AnthropicPhotoModel(client=SimpleNamespace(messages=messages)), messages


def test_one_call_sends_the_masked_photo_and_the_fixed_prompt_only():
    model, messages = _model()
    prompt = photo_look.prompt_for("siding")
    reply = model.look(prompt, _jpeg(640, 480), "image/jpeg")
    (call,) = messages.calls
    assert call["model"] == "claude-haiku-5-5"
    assert call["thinking"] == {"type": "disabled"}
    assert call["max_tokens"] == photo_look.MAX_OUTPUT_TOKENS
    (message,) = call["messages"]
    image, text = message["content"]
    assert image["type"] == "image" and image["source"]["type"] == "base64"
    assert image["source"]["media_type"] == "image/jpeg"
    base64.b64decode(image["source"]["data"], validate=True)
    assert text == {"type": "text", "text": prompt}  # nothing about the claim goes with it
    assert photo_look.parse_reply(reply.text) == LABELS
    assert (reply.tokens_in, reply.tokens_out) == (1310, 40)


def test_a_big_photo_is_shrunk_to_1000px_on_its_long_side_before_it_goes():
    data, media_type = shrink(_jpeg(4000, 3000), "image/jpeg")
    with Image.open(io.BytesIO(data)) as small:
        assert max(small.size) == 1000 and media_type == "image/jpeg"
    model, messages = _model()
    model.look(photo_look.prompt_for("roof"), _jpeg(3000, 4000), "image/jpeg")
    sent = base64.b64decode(messages.calls[0]["messages"][0]["content"][0]["source"]["data"])
    with Image.open(io.BytesIO(sent)) as small:
        assert max(small.size) <= 1000


def test_a_small_photo_goes_as_it_is():
    original = _jpeg(800, 600)
    assert shrink(original, "image/jpeg") == (original, "image/jpeg")


def test_a_small_photo_in_a_format_the_model_does_not_take_becomes_jpeg():
    out = io.BytesIO()
    Image.new("RGB", (400, 300), (90, 90, 90)).save(out, format="TIFF")
    data, media_type = shrink(out.getvalue(), "image/tiff")
    assert media_type == "image/jpeg"
    assert Image.open(io.BytesIO(data)).format == "JPEG"


@pytest.mark.parametrize(
    "error",
    [
        anthropic.APITimeoutError(request=httpx2.Request("POST", "https://gateway.test")),
        anthropic.APIConnectionError(request=httpx2.Request("POST", "https://gateway.test")),
        anthropic.OverloadedError(
            "overloaded",
            response=httpx2.Response(529, request=httpx2.Request("POST", "https://gateway.test")),
            body=None,
        ),
    ],
    ids=["timeout", "connection", "overloaded"],
)
def test_a_slow_or_dropped_call_is_worth_one_more_try(error):
    model, _ = _model(error=error)
    with pytest.raises(TransientModelError):
        model.look(photo_look.prompt_for("roof"), _jpeg(200, 200), "image/jpeg")


def test_no_gateway_key_means_no_model_and_code_checks_only(monkeypatch):
    monkeypatch.delenv(photo_look.GATEWAY_KEY_ENV, raising=False)
    monkeypatch.setenv(photo_look.GATEWAY_URL_ENV, "https://gateway.test")
    with pytest.raises(PhotoModelError):
        AnthropicPhotoModel()
    monkeypatch.setenv(config.AI_SETTING, "anthropic")
    assert config.deps_from_env().model is None


def test_the_photo_model_has_a_price_so_every_call_is_costed():
    from app.modernization.llm_client import model_prices

    assert model_prices("claude-haiku-5-5") == (0.10, 0.50)
