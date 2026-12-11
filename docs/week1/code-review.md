# Week 1 code review: the LLM API client

What I reviewed: `app/modernization/llm_client.py` (new), how `claim_summary.BedrockModel` now
uses it, and the startup check in `app/main.py`. I went through the Friday checklist layer by
layer. Each finding is tagged with its layer and marked **blocks** or **follow-up**.

| # | Layer | Finding | Severity | Status |
| --- | --- | --- | --- | --- |
| 1 | Transport | Two tries at the full 10 s timeout plus backoff meant the claim page could wait ~21 s before falling back. My first fix only covered one model call; the summary can call the model twice (first try + feedback retry), so it could still wait ~20 s. | blocks | Fixed properly in the second pass: one deadline for the whole summary. Every try and wait fits inside it, and the feedback retry is skipped with less than 2 s left (`tests/test_day5_review_fixes.py`). |
| 2 | Transport / Validator | Two retry loops exist: transport (2 tries, transient errors only) and invalid-output (1 retry, Day 4). Worst case is 4 sends for one summary. | follow-up | Bounded and logged (`attempts`, `tries`). Counted in the cost note. Not stacking further. |
| 3 | Config | Before, a missing key only showed up as "unavailable" on the first page view. | blocks | Fixed: `check_at_boot` logs `ai_config ...` at startup. The desk still starts with AI off. |
| 4 | Request builder | Token count before sending is a rough chars/4 estimate. It only guards against a prompt crowding out the answer; real counts come from the response. | follow-up | Fine for a ~3.5k token prompt in a 300k window. Use the provider's count-tokens if prompts grow (RAG in Week 2). |
| 5 | Logger | Error text from the provider could in theory echo a header. | follow-up | Errors are logged as type names only, and `redact()` strips bearer tokens anyway. Test checks prompt, answer and key never reach the log line. |
| 6 | Adapter | Only Bedrock Converse exists. A Google adapter is paper-only this week. | follow-up | Interface is one method (`send`); see `provider-parity.md`. |
| 7 | Transport | No streaming. | follow-up | Not needed: the summary is shown whole after the gate passes, and streaming unchecked text would skip the validator. |
| 8 | Unhappy path tests | 429, 503, 403, timeouts, bad key, budget overflow and invalid output are all tested with fakes (`httpx.MockTransport` / scripted adapter). No network, no tokens. | ok | `tests/test_llm_client.py`, 22 tests. |

Checklist answers:
- Config: the key comes only from the environment; it's read at call time, never stored or logged. Timeout and max tokens are set on purpose.
- Adapter: one interface; the app calls `LLMClient.complete`; tests swap in fakes.
- Request builder: answer room is reserved; prompts come from the versioned library.
- Transport: every call has a timeout; retries are bounded, use backoff with jitter, and only on 408/429/5xx/529/timeouts. Nothing that writes data is retried (the call is read-only).
- Validator: output is parsed and checked by `check_output` before use; failures go to "held back".
- Logger: no key or PII can reach a log line (tested).
- Unhappy path: covered with fakes.

## Second pass: findings from the PR reviews (#12 and #13)

I had both PRs reviewed separately. These were fixed on this branch before merging. Each one has
a test in `tests/test_day5_review_fixes.py`.

| # | Layer | Finding | Status |
| --- | --- | --- | --- |
| 9 | Validator / privacy | Retry feedback reused the gate's messages word for word. A schema error quotes the offending text, so a name, address or AS400 ref the model wrote could go back to Bedrock, and the privacy check didn't run on the retry prompt. | Fixed: only fixed rule sentences go back (`safe_feedback`), and the privacy check runs on the retry prompt too. |
| 10 | Transport / timing | See finding 1: the second model call wasn't inside the 10 s. | Fixed: one shared deadline. |
| 11 | Adapter | Only timeouts and connection errors were caught. `DecodingError` or `TooManyRedirects` reached the page as a 500, and a 3xx reply counted as success. | Fixed: any other httpx error is a permanent error (shown as "unavailable"); only 2xx is an answer. |
| 12 | Config | `LOSS_DESK_AI_TIMEOUT_SECONDS` of 1 or less made every call time out, and below 1 the timeout went negative and raised a 500. | Fixed: zero, negative or non-numeric values fall back to 10; the deadline logic never passes a negative timeout. |
| 13 | Validator | The refusal check missed "I'm sorry", "I'm unable", "I apologize", "Unfortunately" and "can't" with a curly apostrophe, so those refusals were retried and billed twice. | Fixed. |
| 14 | Validator | A failed retry was "held back" or "unavailable" depending on whether the first try cost money, and wasn't cached, so each reload paid for the first try again. | Fixed: if the model answered once, it's "held back" and cached. |

Smaller ones:

| # | Finding | Status |
| --- | --- | --- |
| 15 | An answer that starts with a prose line and then has the JSON ("I can't find the time... {JSON}") was treated as a refusal. | Fixed: anything with a JSON object goes to the gate. |
| 16 | The `llm_call` log line never showed up when the app runs, because `loss_desk.llm` was never switched on. | Fixed: switched on with the summary log. |
| 17 | `ClientConfig.from_env` was unused and would bring back the long wait. | Removed. |
| 18 | The backoff docstring said the wait was twice what the code does. | Fixed. |
| 19 | The stand-in's mode list was out of date, and `bad_once` failed only on the first claim after startup, not once per claim. | Fixed: once per claim. |
| 20 | The retry asks the model to fix an answer it can't see (the first answer isn't sent back). At temperature 0 it often repeats the mistake. | Follow-up, on purpose: sending the answer back would send model-written text again (finding 9). Better rule names in the feedback come first; measure the retry fix rate on live runs. |

All checks after the fixes: ruff, ruff format, pytest (183 passed), check_docs, gitleaks.

## Third pass: Codex review of dev against main

Ran `codex review --base main` (high effort) after #12 and #13 were merged. I checked both
findings in the code before doing anything. Tests are in `tests/test_week1_codex_fixes.py`.

| # | Layer | Finding | Blocks? | Status |
| --- | --- | --- | --- | --- |
| 21 | Validator | The dollar-amount check dropped the cents, so `$100.99` in a note let `$100.01` through, and `$100` let `$100.99` through. Facts were partly covered by the number check, but other fields like open items and the coverage note weren't. | Blocks | Fixed: amounts are compared with cents kept (`1,200` and `1200.00` still match). |
| 22 | Validator | A fact with no numbers isn't checked against its cited note, so a made-up claim ("fire destroyed the building") citing a roof note can pass if it avoids decision words and private details. | Follow-up | Open. A real fix needs a meaning check (overlap with the note, or a second model as a judge), not a regex. The decision-word and privacy rules still apply, and an adjuster reads the cited notes. |

All checks after the fixes: ruff, ruff format, pytest (190 passed), check_docs, gitleaks.

## Fourth pass: Codex review of dev against main, after the readout and demo-prep updates

Ran `codex review --base main` (high effort) again on 10 December. One finding, checked in the code.

| # | Layer | Finding | Blocks? | Status |
| --- | --- | --- | --- | --- |
| 23 | Config | Nothing loads `.env`. `AiSettings.from_env()` reads only the process environment, so starting with `LOSS_DESK_AI=bedrock uv run python run.py` as the demo script said left the key unset and every summary "unavailable" (the start-up check did log the missing key). | Blocks Version A of the demo | Fixed: README and demo script now start with `uv run --env-file .env`, which hands the variables to the process. No code reads `.env` and no new dependency. |
