"""The tool loop both storm assistants run on (Bea, 29 Dec): the model picks the next look-up
from what it just read, our code runs it, and the loop stops on a finishing tool or a limit.

Limits are code, not prompt:

- at most ``max_lookups`` tool calls (15, the pack's advice; the longest file needs about ten);
- a token budget per assistant per claim; going over stops the run;
- a turn that calls no tool, a model error or a personal-details check that fails all stop the
  run and hand the claim to the adjuster with what's known.

Tool errors the model can act on (an unknown tool, a paper id it may not open, a bad argument, a
note in words we don't allow) go back to it as error results; an unknown tool runs nothing.
``RedactionLeft`` never does: it stops the run.
The model's raw text is never logged or kept; only the finishing tool's checked arguments are.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.storm_pipeline.redact import RedactionLeft

LOG = logging.getLogger("loss_desk.storm.assistant")
MAX_LOOKUPS = 15
TOKEN_BUDGET = 120_000  # input + output, per assistant per claim; about 1 to 2 cents on Haiku
# One cap for the whole claim's assistant work: both assistants and the worry step, shared (T33's
# rule, checked before every call). 150,000: Harold Chen (finance), 30 Dec, so a file at the cap
# costs about 2 cents at the measured mix, inside Frank's "a few cents at most"; the largest file
# recorded used about 119,000. T33's 20,000 was set for photo looks before the assistants existed.
CLAIM_TOKEN_CAP = 150_000
FIRST_CALL_ESTIMATE = 2_000  # T33: the largest call so far, 2,000 before the first
MAX_OUTPUT_TOKENS = 1024  # the gateway's ceiling
RETRY_WAITS = (2.0, 6.0, 20.0, 45.0)  # seconds; a throttled or busy gateway gets four more tries

FINISHED = "finished"
LOOKUP_LIMIT = "look-up limit reached"
OVER_BUDGET = "token budget reached"
NO_MODEL = "no model"
MODEL_OFF = "model switched off by the storm lead"
CLAIM_OVER_BUDGET = "over the claim's token cap, needs a person"
MODEL_FAILED = "model unavailable"
NO_TOOL = "stopped without finishing"
PERSONAL_LEFT = "personal-details check stopped it"
TOOL_FAILED = "a look-up failed"


class ToolRefused(Exception):
    """A tool said no in words the model may read and act on (fixed wording, no data)."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict
    run: Callable[..., Any]
    final: bool = False  # calling it ends the run; its checked arguments are the outcome

    def as_api(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass(frozen=True)
class Turn:
    calls: list[ToolCall]
    tokens_in: int | None = None
    tokens_out: int | None = None
    text: str = ""  # kept only in memory for the next turn, never logged


class AssistantModel(Protocol):
    name: str

    def turn(self, system: str, messages: list[dict], tools: list[dict]) -> Turn: ...


class AssistantModelError(Exception):
    """The model couldn't be reached or answered in a shape we can't use."""


@dataclass
class Run:
    stop: str
    outcome: dict | None = None
    lookups: list[dict] = field(default_factory=list)  # {"tool", "args"} in order
    tokens_in: int = 0
    tokens_out: int = 0
    calls: int = 0

    @property
    def finished(self) -> bool:
        return self.stop == FINISHED


def _result_block(call: ToolCall, content: Any, error: bool = False) -> dict:
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    block = {"type": "tool_result", "tool_use_id": call.id, "content": text}
    if error:
        block["is_error"] = True
    return block


class ClaimBudget:
    """The claim's shared token cap (T33), for assistants that run side by side.

    Before each call an assistant reserves the largest call seen so far on this claim (2,000
    before the first); if tokens spent plus what is already reserved plus that would pass the cap,
    the call is not made. After the call the reservation is swapped for what it really spent. A
    lock keeps the two assistants from both slipping under the cap at once.
    """

    def __init__(self, cap: int = CLAIM_TOKEN_CAP, first_estimate: int = FIRST_CALL_ESTIMATE):
        self.cap = cap
        self.used = 0
        self.held = 0
        self.largest = first_estimate
        self.over = False
        self._lock = threading.Lock()

    def reserve(self) -> int | None:
        with self._lock:
            estimate = self.largest
            if self.used + self.held + estimate > self.cap:
                self.over = True
                return None
            self.held += estimate
            return estimate

    def spend(self, held: int, tokens: int) -> None:
        with self._lock:
            self.held -= held
            self.used += tokens
            self.largest = max(self.largest, tokens)

    def release(self, held: int) -> None:
        with self._lock:
            self.held -= held


class _SwitchedOff:
    """Stands in for the model when the storm lead has switched it off (T33): no call is made,
    and the run says why, so the adjuster's page doesn't read as a missing key."""

    name = None

    def __repr__(self) -> str:
        return "SWITCHED_OFF"


SWITCHED_OFF = _SwitchedOff()


def run_assistant(
    model: AssistantModel | None,
    system: str,
    opening: str,
    tools: list[ToolSpec],
    *,
    max_lookups: int = MAX_LOOKUPS,
    token_budget: int = TOKEN_BUDGET,
    on_call: Callable[[Turn | None, str], None] | None = None,
    nudges: int = 1,
    claim_budget: ClaimBudget | None = None,
) -> Run:
    """Run one assistant on one claim. ``on_call(turn, outcome)`` sees every model call, for
    the cost table; it gets token counts and an outcome word, never the reply's text."""
    run = Run(stop=NO_TOOL)
    if model is None or model is SWITCHED_OFF:
        run.stop = MODEL_OFF if model is SWITCHED_OFF else NO_MODEL
        return run
    by_name = {t.name: t for t in tools}
    final_names = [t.name for t in tools if t.final]
    api_tools = [t.as_api() for t in tools]
    messages: list[dict] = [{"role": "user", "content": opening}]
    while True:
        # Before every call, so no path (a reminder included) can spend past the budget.
        if run.tokens_in + run.tokens_out >= token_budget:
            run.stop = OVER_BUDGET
            return run
        held = claim_budget.reserve() if claim_budget else 0
        if held is None:  # the claim's shared cap: no call, a person takes it
            run.stop = CLAIM_OVER_BUDGET
            return run
        try:
            turn = model.turn(system, messages, api_tools)
        except AssistantModelError as error:
            LOG.warning("assistant_model_failed kind=%s", type(error).__name__)
            if claim_budget:
                claim_budget.release(held)
            if on_call:
                on_call(None, "failed")
            run.stop = MODEL_FAILED
            return run
        except BaseException:
            if claim_budget:
                claim_budget.release(held)
            raise
        run.calls += 1
        run.tokens_in += turn.tokens_in or 0
        run.tokens_out += turn.tokens_out or 0
        if claim_budget:
            claim_budget.spend(held, (turn.tokens_in or 0) + (turn.tokens_out or 0))
        if on_call:
            on_call(turn, "ok")
        if not turn.calls:
            if nudges <= 0 or not final_names:
                run.stop = NO_TOOL
                return run
            # One reminder, in fixed words: a turn of plain text doesn't end the file.
            nudges -= 1
            messages.append({"role": "assistant", "content": turn.text or "(no reply)"})
            messages.append(
                {"role": "user", "content": f"End this file now by calling {final_names[0]}."}
            )
            continue
        assistant_blocks: list[dict] = []
        if turn.text:
            assistant_blocks.append({"type": "text", "text": turn.text})
        assistant_blocks += [
            {"type": "tool_use", "id": c.id, "name": c.name, "input": c.args} for c in turn.calls
        ]
        messages.append({"role": "assistant", "content": assistant_blocks})
        results = []
        for call in turn.calls:
            spec = by_name.get(call.name)
            if not isinstance(call.args, dict):
                results.append(_result_block(call, "Tool input must be an object.", True))
                continue
            if spec is None:
                results.append(_result_block(call, f"There is no tool called {call.name}.", True))
                continue
            if not spec.final and len(run.lookups) >= max_lookups:
                run.stop = LOOKUP_LIMIT
                return run
            try:
                content = spec.run(**call.args)
            except RedactionLeft:
                run.stop = PERSONAL_LEFT
                return run
            except (ToolRefused, LookupError, ValueError, TypeError, AttributeError) as error:
                results.append(_result_block(call, _safe_error(error), True))
                if not spec.final:
                    run.lookups.append({"tool": call.name, "args": call.args, "refused": True})
                continue
            except Exception as error:  # noqa: BLE001 - one file stops; the run goes on
                # The type only: a message could hold claim text. The file goes to the adjuster.
                LOG.warning(
                    "assistant_tool_failed tool=%s kind=%s", call.name, type(error).__name__
                )
                run.stop = TOOL_FAILED
                return run
            if spec.final:
                run.outcome = content
                run.stop = FINISHED
                return run
            run.lookups.append({"tool": call.name, "args": call.args})
            results.append(_result_block(call, content))
        messages.append({"role": "user", "content": results})


def _safe_error(error: Exception) -> str:
    """Our own fixed wording for refusals; a bad argument gets a generic line, so a Python
    message (which could echo an argument) never goes back unchecked."""
    if isinstance(error, ToolRefused) or (
        isinstance(error, LookupError) and not isinstance(error, KeyError)
    ):
        return str(error)
    if isinstance(error, TypeError | AttributeError | KeyError):
        return "Those arguments don't fit this tool; check its input schema."
    return str(error) if len(str(error)) < 200 else "That value isn't allowed here."


@dataclass
class SavedAnswers:
    """A model that replays saved turns, for tests: each item is a list of (tool, args)."""

    turns: list[list[tuple[str, dict]]]
    name: str = "saved-answers"
    seen: list[list[dict]] = field(default_factory=list)  # tool results the model was given

    def turn(self, system: str, messages: list[dict], tools: list[dict]) -> Turn:
        if (
            messages
            and messages[-1]["role"] == "user"
            and isinstance(messages[-1]["content"], list)
        ):
            self.seen.append(messages[-1]["content"])
        if not self.turns:
            return Turn(calls=[], tokens_in=10, tokens_out=5)
        step = self.turns.pop(0)
        calls = [ToolCall(f"call-{len(self.seen)}-{i}", n, a) for i, (n, a) in enumerate(step)]
        return Turn(calls=calls, tokens_in=100, tokens_out=20)


class AnthropicAssistantModel:
    """Claude Haiku 5.5 through the FDE gateway's Anthropic route, with tools.

    Thinking off, so the gateway's 1,024-token ceiling is all answer. One try per call: a busy
    or slow gateway stops the run and the claim goes to the adjuster.
    """

    def __init__(self, client=None, model: str | None = None, sleep=None) -> None:
        import os
        import time

        self.sleep = sleep or time.sleep
        from app.modernization.llm_client import ANTHROPIC_PHOTO_MODEL, model_prices
        from app.storm_pipeline.photo_look import GATEWAY_KEY_ENV, GATEWAY_URL_ENV

        self.name = model or ANTHROPIC_PHOTO_MODEL
        if model_prices(self.name) is None:
            raise AssistantModelError(f"{self.name!r} has no price; the assistants stay off")
        if client is None:
            url, key = os.environ.get(GATEWAY_URL_ENV), os.environ.get(GATEWAY_KEY_ENV)
            if not url or not key:
                raise AssistantModelError(f"{GATEWAY_URL_ENV} or {GATEWAY_KEY_ENV} is not set")
            import anthropic

            client = anthropic.Anthropic(
                base_url=url.rstrip("/"), api_key=key, max_retries=0, timeout=60.0
            )
        self.client = client

    def turn(self, system: str, messages: list[dict], tools: list[dict]) -> Turn:
        import anthropic

        # Haiku with thinking off; Sonnet 5.6 refuses "disabled", so it gets no setting.
        extra = {"thinking": {"type": "disabled"}} if "haiku" in self.name else {}
        busy = (
            anthropic.RateLimitError,
            anthropic.APITimeoutError,
            anthropic.APIConnectionError,
            anthropic.InternalServerError,
        )
        for wait in (*RETRY_WAITS, None):
            try:
                response = self.client.messages.create(
                    model=self.name,
                    max_tokens=MAX_OUTPUT_TOKENS,
                    **extra,
                    system=system,
                    tools=tools,
                    messages=messages,
                )
                break
            except busy as error:
                if wait is None:
                    raise AssistantModelError(type(error).__name__) from None
                self.sleep(wait)
            except anthropic.APIError as error:
                raise AssistantModelError(type(error).__name__) from None
        calls, text = [], []
        for block in response.content:
            kind = getattr(block, "type", "")
            if kind == "tool_use":
                calls.append(ToolCall(block.id, block.name, dict(block.input or {})))
            elif kind == "text":
                text.append(block.text)
        usage = getattr(response, "usage", None)
        return Turn(
            calls=calls,
            tokens_in=getattr(usage, "input_tokens", None),
            tokens_out=getattr(usage, "output_tokens", None),
            text="".join(text).strip(),
        )
