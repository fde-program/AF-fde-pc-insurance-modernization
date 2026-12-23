# T14: Find the one missing item, with rules, not the model

## User story

As an adjuster, I want the desk to tell me which item is still missing on a claim, so that I
stop comparing coverage, evidence and status by hand.

## Status

Done (21 Dec): `app/modernization/missing_item.py`, tests in
`tests/test_t14_missing_item.py`. The "stuck status" rule is not built: Luis (23 Dec, 2:32
PM) said to keep the wait time as a written, unconfirmed assumption and out of the build.

Answers and working assumptions (23 Dec), from Luis's email of 23 Dec and Kwame's chat:

- Evidence: "two verified records" is the only rule; no evidence type is required by loss type.
- Stuck: a Submitted or Evidence-required claim would count as stuck after 14 days. Nothing is
  built on this number yet.
- Two or more items missing: the blocking item comes first and the rest are listed under it, so the
  adjuster can ask for everything in one call (agreed with Kwame in chat, 23 Dec).

## Background

Working out what's missing is a fixed comparison, so it's plain Python: cheaper, faster, the
same answer every time, and fully testable. The model is not used for this step (see T15 for
the one place it is).

## Done when

- [x] Each kind of missing item from T13 is a rule in code, with a test per rule, except
      "stuck status": that rule is not built until Luis confirms the wait time (14 days is a
      working assumption, unconfirmed and kept out of the build).
- [x] For a claim, the check returns the missing items in priority order, or "nothing missing".
- [x] Coverage is read only through `coverage_view`. A gen-1 limit of 0 counts as "not
      migrated", never as $0.
- [x] A decided claim is never reported as missing anything; it is shown as decided.
- [x] The check only reads. It never changes a claim, evidence, history or a payment.
