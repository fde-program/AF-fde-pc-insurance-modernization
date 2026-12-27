# T33: Holds only the setter lifts, and limits that send odd cases to a person

## User story

As Frank, I want an adjuster to be able to stop the background work on a claim, and only that
adjuster to restart it, and I want a claim that eats too much time or money sent to a person, so
that nothing runs away in the night.

## Status

Draft, 27 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **1.5 hours**. "Holds" and "Limits" in
the [step list](../week4/step-list.md).

## What changes

- A holds table in our own store, with an append-only log: who set it, when, why; who lifted it,
  when. A lift by anyone but the setter is refused and logged.
- Who is acting comes from the sign-in, never from what is typed.
- Limits: 4 photos per claim per run, 2 model calls per photo, 20,000 tokens per claim counted in
  the state (the runner's `--cap-tokens` set the same), `recursion_limit` 25, one runner at a time
  with photo looks fanned out at `max_concurrency` 4.
- Before every model call the graph checks the claim's tokens. Over budget: no more calls, a "needs
  a person" finding.

## Done when

- [ ] Given an adjuster's hold on RB-7804, when a photo for RB-7804 is queued and run, then
      `steps_ran` ends at the hold check and no model call is made.
- [ ] Given another adjuster tries to lift that hold, then it is refused, the hold stays, and the
      log has the refused attempt with who and when.
- [ ] Given the setter lifts it, then the next job runs in full and the log has the lift.
- [ ] Given a claim with 5 photos (test fixture), then `steps_ran` shows `photo_look` 4 times and
      `limits`, and the fifth is listed for a person with no call made.
- [ ] Given a fake model that reports 15,000 tokens per call, when a claim with 2 photos runs, then
      the second photo is not sent, `steps_ran` shows `limits` then `needs_person`, and the claim has
      a "needs a person: over budget" finding.
- [ ] Given a graph made to loop (test only), then it stops at the recursion limit and the claim
      gets a "needs a person" finding, not a crash.
- [ ] Given 6 photo looks fanned out, then at most 4 run at once (test counts in-flight calls).

## No case

- A storm lead can't lift an adjuster's hold. They can only `retry` a claim the budget stopped,
  and that is logged.

## Failure case

- The holds store can't be read: the job treats the claim as held, makes no model call and says
  so. It never runs a claim it can't check for a hold.

## Open

- Q for Frank: when the adjuster who set a hold is away (it's the holidays), who may lift it?
  Working assumption: nobody else this week; the claim waits.
- Q for Frank: are 20,000 tokens per claim and 4 photos per run the right limits?
