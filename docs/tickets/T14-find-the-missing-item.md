# T14: Find the one missing item, with rules, not the model

## User story

As an adjuster, I want the desk to tell me which item is still missing on a claim, so that I
stop comparing coverage, evidence and status by hand.

## Status

Not started (21 Dec).

## Background

Working out what's missing is a fixed comparison, so it's plain Python: cheaper, faster, the
same answer every time, and fully testable. The model is not used for this step (see T15 for
the one place it is).

## Done when

- [ ] Each kind of missing item from T13 is a rule in code, with a test per rule.
- [ ] For a claim, the check returns the missing items in priority order, or "nothing missing".
- [ ] Coverage is read only through `coverage_view`. A gen-1 limit of 0 counts as "not
      migrated", never as $0.
- [ ] A decided claim is never reported as missing anything; it is shown as decided.
- [ ] The check only reads. It never changes a claim, evidence, history or a payment.
