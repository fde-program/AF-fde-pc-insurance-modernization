# T21: Prove it finds the right gap

## User story

As Dana, I want numbers showing the assistant finds the right missing item, misses included, so
that I can judge it before adjusters rely on it.

## Working assumption (open)

Dana asked on 24 Dec for a working assumption in each ticket, marked open. These hold until
she answers; none is a decision.

- No go-ahead yet, so there is no live run: the checklist facts are not sent to Bedrock, and the
  offline results stand.

## Status

Approved by Luis (21 Dec, after fixes). Waiting on Dana's go-ahead for the live run. The offline part is done: results in
[next-request-evaluation.md](../next-request-evaluation.md), 6/6 and 6/6, no unsafe notes, no
misses. The live run on Bedrock is waiting on Dana's go-ahead to send the checklist facts to the
AI service (the same question as Week 1). Nothing more can close until she answers.

## Done when

- [x] A test set of claims with the known missing item for each, written before tuning, plus a
      held-out set run once with settings unchanged.
- [x] Results: how many it got right, how many it got wrong, and how many it said "not sure". "Not sure" = the
      check said it couldn't read the coverage, status or evidence; it is 0 on both sets.
- [x] Every draft note is checked for decision wording and policyholder details; the target is
      zero of each.
- [x] Runs with no network, with the model stood in, as part of `pytest`.
- [x] Misses go to Dana by email the same day they're found. The offline run found none, and
      Dana was told the offline results on 21 Dec.
- [ ] Waiting on Dana's go-ahead: the live run on Bedrock, with its results emailed to her the
      same day and any misses named in Monday's demo.
