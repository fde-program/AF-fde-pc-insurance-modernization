# Week 1 readout: Juniper Vale Loss Desk

## For Dana (outcome)

- Supervisors get a morning evidence summary on each claim page, written from the notes only,
  with every fact pointing at its note. If the AI can't help, the page says so and the notes are
  still there. The desk never stops because of the AI.
- Claim 250902 always shows your exact sentences for the missing dwelling limit and deductible.
  No amount is ever made up.
- No policyholder names, addresses or old AS400 references go to the model or the logs.
- Cost: about $0.0006 per summary on Nova Lite (worst case with a retry ~$0.0012), with a daily
  cap of $20 that switches the AI off, not the desk.
- Open from you: question 1 (live use of the model) and ticket T8 sign-off.

## Technical evidence

| Claim | Evidence |
| --- | --- |
| Summary is grounded and gated | `check_output` in `app/modernization/evidence_prompt.py`; `tests/test_evidence_prompt.py` |
| One seam for every model call | `app/modernization/llm_client.py`; `docs/week1/code-review.md` |
| Fails safe | `summarize_claim` outcomes ai / held_back / unavailable; `tests/test_claim_summary.py`, `tests/test_day4_guardrails.py` |
| Bounded retries, tested offline | `tests/test_llm_client.py` (429, 5xx, timeout, bad key, budget, invalid output) |
| Prompt is versioned | `prompts/README.md`, `app/modernization/prompt_library.py` |
| Provider swap is cheap | `docs/week1/provider-parity.md` |
| Cost | `docs/cost-estimate.md`, `notes/day4-tokens-and-guardrails.md` |
| Reviewed, fixes tested | `docs/week1/code-review.md` (findings 1-22, follow-ups marked); `tests/test_day5_review_fixes.py`, `tests/test_week1_codex_fixes.py` |

All checks: ruff, ruff format, pytest (190 passed), check_docs, gitleaks.

## Claude Code retro

- **Kept:** writing tests with a fake model before touching the real one. Every unhappy path
  (429, timeout, refusal, bad JSON) was tested without spending a token, and when I changed the
  client the old summary tests caught nothing broken, which is how I knew the refactor was safe.
- **Dropped:** letting it write prompt changes straight into the live prompt. On Day 3 a
  "small" wording change made Nova Lite copy the schema into its answer. Now a prompt change has
  to bump the version (the fingerprint test enforces it) and get an eval run first.
