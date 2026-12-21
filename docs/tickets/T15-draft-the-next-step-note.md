# T15: Draft the next-step note

## User story

As an adjuster, I want a short draft note saying what's missing and the next step, so that I
can edit it and send it instead of writing it from scratch.

## Status

Done (21 Dec): `app/modernization/next_step_note.py`, tests in
`tests/test_t15_next_step_note.py`. The code-owned checklist always shows under the AI wording.

## Background

Dana: "it suggests, my adjusters decide." The note is a draft for the adjuster, never sent by
the assistant.

## Done when

- [x] The note is built from T14's result only. The model may word it, but it can't add facts.
- [x] The note states facts only: no approve, deny, pay or similar decision wording, checked in
      code before it is shown.
- [x] No policyholder name, address, contact details, claim narrative or AS400 case reference is
      sent to the model or written to a log.
- [x] Claim 250902 uses the client's exact sentence: "The dwelling limit never came over from
      the old system, so it can't be shown." (Same for its deductible.)
- [x] If the model is off, slow, over budget or its draft fails a check, the adjuster gets a
      plain template note with the same facts, and the reason (see T19).
- [x] The adjuster can edit or discard the draft. Nothing is saved or sent without them.
