# T22: Record a turned-down draft for the auditors

## User story

As Dana, I want a record each time an adjuster turns down a suggested note, so that I can show my
auditors that a suggestion was made and a person chose not to use it.

## Status

Proposed (22 Dec), waiting on Dana: she asked on 21 Dec what her auditors could see when a draft
is turned down. The proposal went to her on 22 Dec. Nothing is built until she confirms.

## Done when

- [ ] Clicking "Discard draft" records one audit entry: who (from the sign-in), when, the claim
      number and the codes of the missing items the draft named.
- [ ] The draft text is never stored, and the claim, its evidence and its status don't change.
- [ ] The entry is written through a service that checks the adjuster may view the claim, in
      the same transaction as the audit row, the same way as every other change on the desk.
- [ ] People without `view_claim` and system accounts are refused, and the refusal reveals
      nothing.
- [ ] A test for each box above, in a new test file.
- [ ] Nadia gets the change to check before it ships, because the panel is no longer read-only.
