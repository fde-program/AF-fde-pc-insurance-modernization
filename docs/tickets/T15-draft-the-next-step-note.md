# T15: Draft the next-step note

## User story

As an adjuster, I want a short draft note saying what's missing and the next step, so that I
can edit it and send it instead of writing it from scratch.

## Status

Done (21 Dec): `app/modernization/next_step_note.py`, tests in
`tests/test_t15_next_step_note.py`.

What the adjuster sees today: the claim page shows the note written from the rules, labelled
"Written from the rules, no AI", so opening a claim makes no model call and costs nothing. The AI
wording is built and tested behind the same checks, and is turned on only when Dana agrees to
send these facts to the AI service. When it is on, the full checklist always shows under the AI
wording, so no gap can be dropped.

## Background

Dana: "it suggests, my adjusters decide." The note is a draft for the adjuster, never sent by
the assistant.

## Done when

- [x] The note is built from T14's result only. The model may word it, but it can't add facts.
- [x] The note states facts only: no approve, deny, pay or similar decision wording, checked in
      code before it is shown.
- [x] No policyholder name, address, contact details, claim narrative or AS400 case reference is
      sent to the model or written to a log.
- [x] A claim with a limit that never came over (like 250902's) uses the client's exact sentence:
      "The dwelling limit never came over from the old system, so it can't be shown." (Same for
      its deductible.) 250902 itself is decided, so it gets no next-step note; the sentence shows
      on it through T18's alert. (tests: test_client_wording_for_not_migrated_limit_must_stay_exact)
- [x] If the model is off, slow, over budget or its draft fails a check, the adjuster gets a
      plain template note with the same facts, and the reason (see T19).
- [x] The adjuster can edit or discard the draft. Nothing is saved or sent without them.
