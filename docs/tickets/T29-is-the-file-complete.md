# T29: Is the file complete? Say what's missing and draft the ask

## User story

As an adjuster, I want to see what's still missing on a storm claim, and a draft asking the
customer for it, so that I stop losing the morning chasing photos that don't show the damage.

## Status

Draft, 27 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **1.5 hours**. Steps 5, 9 and 14 in the
[step list](../week4/step-list.md).

## What changes

- The report's loss location becomes one fixed part label in plain code. The 29 location values in
  the 100 reports are mapped; anything else is "other" and goes to a person.
- Rules, most important first: no photo of the reported part; only "too dark" photos; no estimate
  or invoice; a photo the AI couldn't look at (no model, or over budget).
- A draft request from a fixed template for each missing item. It is a draft on the adjuster's
  page; nothing is sent. The draft step can read only the claim's submission id and the missing
  items, never a flag, a past claim or a hold.

## Done when

- [ ] Given RB-7811 with only photo P24 (too dark), when the claim runs, then the missing list's
      first item is "a photo of the west wall siding in daylight", and `steps_ran` shows the
      complete-file check and the draft step ran.
- [ ] Given RB-7811 after the reply brings P25 (siding torn off), when the reply job runs, then
      "photo of the siding" is no longer missing and the earlier draft is marked withdrawn.
- [ ] Given RB-7802 (fence, P04 shows fence sections down, estimate PC-204 on file), when the claim
      runs, then `steps_ran` shows `complete` and `request_draft` ran, nothing is missing, and no draft
      is made.
- [ ] Given the draft step, when a test inspects what it was given, then it holds only the
      submission id and missing items: no finding, no past claim, no hold reason (test fails if
      any other key is present).
- [ ] Given the no-model path, when RB-7811 runs, then the missing list says "photos not looked at
      by the AI; the adjuster looks" instead of guessing.

## No case

- A decided claim gets no missing list and no draft.

## Failure case

- A loss location we've never seen ("Pool house") maps to "other": the photo check is skipped for
  the reported part and the report says "part not recognised; check by hand". No guess.

## Open

- Q for Frank: which papers must a storm file hold before it counts as complete (an estimate, an
  invoice, or either)? Working assumption: either one.
