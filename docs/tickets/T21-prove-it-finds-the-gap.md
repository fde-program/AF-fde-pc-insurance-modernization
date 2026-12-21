# T21: Prove it finds the right gap

## User story

As Dana, I want numbers showing the assistant finds the right missing item, misses included, so
that I can judge it before adjusters rely on it.

## Status

Not started (21 Dec).

## Done when

- [ ] A test set of claims with the known missing item for each, written before tuning, plus a
      held-out set run once with settings unchanged.
- [ ] Results: how many it got right, how many it got wrong, and how many it said "not sure".
- [ ] Every draft note is checked for decision wording and policyholder details; the target is
      zero of each.
- [ ] Runs with no network, with the model stood in, as part of `pytest`.
- [ ] Misses go to Dana by email the same day, and the open ones are named in Monday's demo.
