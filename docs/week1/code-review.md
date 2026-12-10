# Week 1 code review: the LLM API client

What I reviewed: `app/modernization/llm_client.py` (new), how `claim_summary.BedrockModel` now
uses it, and the startup check in `app/main.py`. I went through the Friday checklist layer by
layer. Each finding is tagged with its layer and marked **blocks** or **follow-up**.

| # | Layer | Finding | Severity | Status |
| --- | --- | --- | --- | --- |
| 1 | Transport | Two tries at the full 10 s timeout plus backoff meant the claim page could wait ~21 s before falling back. | blocks | Fixed: each try gets half the budget, so the worst case fits in 10 s (test `test_summary_worst_case_wait_fits_the_page_timeout`). |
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

A Codex review of the PR is the second opinion; its findings get added here.
