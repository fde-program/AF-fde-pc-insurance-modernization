# T5: Don't get in the desk's way

## User story

As the Claims Operations Director, I want claims work to carry on if the AI is slow, down, over budget or switched off, so that the desk never stops.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). The checklist below has not been re-checked box by box, so the ticket stays open; anything not built is carried forward.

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

- [ ] Every existing page and action works the same as before, and the existing tests pass
      without changes.
- [ ] One setting switches the AI off.
- [ ] Whenever the AI is switched off, slow, down or over budget, the supervisor sees, within 10
      seconds (or whatever wait Dana picks, question 8 in the README):
  - [ ] the claim's original evidence notes, in full, exactly as they'd see them without AI
  - [ ] one plain message above them: "AI summary unavailable right now. The evidence notes below
        are complete."
  - [ ] no error page, blank box, spinner that never ends, or technical error code
- [ ] A question typed while the AI is unavailable gets the same message plus links to the
      matching evidence notes. The lines about missing limits, such as claim 250902's, come
      straight from the claim's coverage and still appear.
- [ ] If the AI is working but its summary fails our checks (for example a decision word, a
      missing link, or an amount that isn't in the notes), the supervisor never sees that summary.
      They see the full evidence notes and one plain message: "AI summary held back: it didn't
      pass our checks. The evidence notes below are complete."
- [ ] Every summary is labelled either "Written by AI" or "No AI summary", so a supervisor can
      always tell which they are reading. The 250902 lines and the evidence links show either way.
- [ ] A failed AI request never stops someone saving their work.
- [ ] The AI feature never writes to claims, evidence, the history or payment instructions, and a
      test checks this.
- [ ] The partner feed, the Polaris feed and payment instructions aren't affected.
- [ ] The operations guide has a short section on how to switch the AI off in an emergency.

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
