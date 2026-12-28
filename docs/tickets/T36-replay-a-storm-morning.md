# T36: Replay a storm morning, with one photo dropped in live

## User story

As Frank, I want to watch a storm morning replayed through the new design, with one photo dropped
in while I watch, so that I can see files arrive, get checked in the background and land on the
adjuster's page before anyone opens them.

## Status

Draft, 27 Dec; Frank's answers folded in 28 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **2 hours**. For Friday's delivery (pull
request Thu 31 Dec, noon). Uses every step in the [step list](../week4/step-list.md).

## What changes

- `scripts/storm_replay.py` queues the first 12 claims' events in time order through the runner:
  each report (`report:` + submission id, by `received_on`), each paper (`paper:` + document id,
  by `arrives_on`), each customer reply (`reply:` + id) and one wake-up a day. Then it runs the
  queue and prints one line per job: claim, event, the nodes that ran, findings written, tokens.
- It stops before the live drop and waits. The live photo for Monday's storm morning (4 Jan) is
  RB-7811's siding photo P25, which answers the "too dark" request (our pick, Frank, 28 Dec).
  RB-7802's P05 (the car plate) stays covered by T32's tests. The replay holds back the reply that carries it, and dropping it
  queues that reply and its `photo:` job and runs them.
- Then it opens the adjuster's page (`report.py render`, read-only) for the claims touched.
- It runs with the model off by default, so the replay costs nothing and always gives the same
  result. A `--model` switch uses the real model within the day's budget.

## Done when

- [ ] Given a fresh store and the 12 claims loaded, when the replay runs, then every job is `done`
      or `waiting`, and each job's `steps_ran` matches the step list's order for its event kind
      (test with the model off).
- [ ] Given the replay run twice, then the second run queues nothing new and writes no new findings.
- [ ] Given the live drop of P25 on RB-7811, then one new job runs, its `steps_ran` shows
      `photo_gate` before `photo_look` for P25 only, and the "too dark" request is withdrawn.
- [ ] Given the replay output, then it holds submission ids, node names, counts and tokens only:
      no name, address, narrative or message text.

## No case

- A photo dropped in for a claim that isn't loaded is refused with "claim not loaded", and nothing
  is queued.

## Failure case

- The process is stopped halfway through the replay. Run again, it picks up the queued jobs, and no
  finding is written twice (same check as T32).

## Answered

- Frank, 28 Dec: the live drop on Monday's storm morning (4 Jan) is RB-7811's siding photo P25, our
  pick, because it shows a file going from incomplete to complete.
