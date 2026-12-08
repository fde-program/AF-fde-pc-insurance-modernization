# T5: Don't get in the desk's way

Dana was clear that the desk can't stop. If the AI service is slow, down or over budget, claims
work carries on as if it weren't there.

## Done when

- [ ] Every existing page and action works the same as before, and the existing tests pass
      without changes.
- [ ] One setting turns the AI feature off, and the desk works normally with it off.
- [ ] If the AI service is slow, down or out of budget, the supervisor sees, within a time limit
      (10 seconds to start with, to be agreed with Dana):
  - [ ] the claim's original evidence notes, in full, exactly as they'd see them without AI
  - [ ] one plain message above them: "AI summary unavailable right now. The evidence notes below
        are complete."
  - [ ] no error page, blank box, spinner that never ends, or technical error code
- [ ] A failed AI call never shows an error page on a claim or stops someone saving their work.
- [ ] The AI feature never writes to claims, evidence, the audit log or payment instructions, and a
      test checks this.
- [ ] Partner intake, the Polaris import and payment dispatch aren't affected.
- [ ] `docs/operations.md` has a short section on how to switch it off in an emergency.

## Not in this ticket

Production monitoring and alerting.

## Pointers

Don't show the deterministic gateway's output as if it were a summary; it only trims text. Show
the message and the original notes instead. Test the timeout and service-down paths, not just the
happy path (T8 covers how to fake those without a network).

"Existing tests pass without changes" is literal: `tests/test_handoff.py` checks fixed hashes of
`test_modernization_baseline.py`, `test_security.py`, `test_fnol_v1.py`, `test_outbox.py` and the
ADRs, so new tests go in new files.
