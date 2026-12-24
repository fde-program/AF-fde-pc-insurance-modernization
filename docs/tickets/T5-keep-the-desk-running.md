# T5: Don't get in the desk's way

## User story

As the Claims Operations Director, I want claims work to carry on if the AI is slow, down, over budget or switched off, so that the desk never stops.

## Working assumption (open)

Dana asked on 24 Dec for a working assumption in each ticket, marked open. These hold until
she answers; none is a decision.

- Question 8 (how long to wait): 10 seconds before "AI summary unavailable", as built.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Re-checked box by box on 22 Dec 2026: 13 of 13 done; the open boxes say why.

Status on 9 Dec: In progress in [PR #9](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/9):
the AI-off setting, the "AI summary unavailable" and "AI summary held back" messages, and the
"Written by AI" / "No AI summary" labels are built and tested offline (added 9 December 2026 at
Dana's request).

Pull requests:

- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)

## Background

Dana was clear that the desk can't stop. If the AI service is slow, down, over budget or switched
off, claims work carries on as if it weren't there.

## Done when

- [x] Every existing page and action works the same as before, and the existing tests pass.
      (full test suite passes; pinned files unchanged, tests/test_handoff.py. Behaviour is
      unchanged, but three inherited assertions were updated when page wording changed:
      tests/test_mirror_import.py and tests/test_legacy_data.py, 22 and 23 Dec)
- [x] One setting switches the AI off. (LOSS_DESK_AI, off by default; test tests/test_claim_summary.py)
- [x] Whenever the AI is switched off, slow, down or over budget, the supervisor sees, within 10
      seconds (or whatever wait Dana picks, question 8 in the README): (10-second wait in app/modernization/llm_client.py; tests in tests/test_claim_summary.py)
  - [x] the claim's original evidence notes, in full, exactly as they'd see them without AI (evidence register always shown; tests/test_claim_summary.py)
  - [x] one plain message above them: "AI summary unavailable right now. The full evidence
        record is below." When the AI is switched off on purpose, the message says so instead:
        "AI summaries are switched off. The full evidence record is below."
        (app/modernization/claim_summary.py; tests/test_claim_summary.py; it
        said "the evidence notes below are complete" until 23 Dec, which was untrue on a claim
        with no evidence yet)
  - [x] no error page, blank box, spinner that never ends, or technical error code (slow, down and over-budget stand-ins show the message; tests/test_claim_summary.py)
- [x] A question typed while the AI is unavailable gets the same message plus links to the
      matching evidence notes. The lines about missing limits, such as claim 250902's, come
      straight from the claim's coverage and still appear. (note search with links in app/modernization/claim_summary.py; tests/test_claim_summary_search.py, including test_a_question_while_the_ai_is_down_gets_the_message_and_links; 250902 lines in tests/test_claim_summary.py)
- [x] If the AI is working but its summary fails our checks (for example a decision word, a
      missing link, or an amount that isn't in the notes), the supervisor never sees that summary.
      They see the full evidence notes and one plain message: "AI summary held back: it didn't
      pass our checks. The full evidence record is below." (tests/test_claim_summary.py, held-back test)
- [x] Every summary is labelled either "Written by AI" or "No AI summary", so a supervisor can
      always tell which they are reading. The 250902 lines and the evidence links show either way. (both labels in app/modernization/claim_summary.py; tests/test_claim_summary.py)
- [x] A failed AI request never stops someone saving their work. (the summary runs only on the claim page view; no save route calls it, app/routes/web.py)
- [x] The AI feature never writes to claims, evidence, the history or payment instructions, and a
      test checks this. (tests/test_claim_summary.py, summary-never-writes test)
- [x] The partner feed, the Polaris feed and payment instructions aren't affected. (FNOL, mirror import and outbox tests pass; the mirror import test's expected page wording was updated on 23 Dec, its checks are otherwise the same)
- [x] The operations guide has a short section on how to switch the AI off in an emergency. (docs/operations.md, "Switching the AI summary off")

## Not in this ticket

Production monitoring and alerting.

## Pointers

The operations guide is `docs/operations.md`. Don't show the deterministic gateway's output as if
it were a summary; it only trims text. Show the message and the original notes instead. Test the
switched-off, timeout and service-down paths, not just the happy path (T8 covers faking those
without a network). "Existing tests pass without changes" is literal: `tests/test_handoff.py`
checks fixed hashes of `test_modernization_baseline.py`, `test_security.py`, `test_fnol_v1.py`,
`test_outbox.py`, the ADRs and `handoff/example-engineering-evidence.json`, so new tests go in
new files.
