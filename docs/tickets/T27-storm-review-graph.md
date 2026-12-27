# T27: A storm review that runs in the background, with every step on record

## User story

As Frank, I want each storm claim checked in the background whenever something new arrives, so
that my adjusters open a file that's already been looked over, and I can see which checks ran.

## Status

Draft, 27 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **2.5 hours**. Steps 1 to 3, 15, 16 and
18 in the [step list](../week4/step-list.md).

## What changes

- A LangGraph graph, `app/storm_pipeline/graph.py`, run by the client's `tools/storm/job_runner.py`
  with `--graph app.storm_pipeline.graph:build`. One job per claim and event, as the runner keys
  them.
- A typed state (`StormReview`). Every list that more than one step adds to has a reducer. Every
  step adds its own name to `steps_ran`.
- The routes are edges in the graph, never words in a model's reply. The graph prints as a
  diagram (`docs/week4/storm-graph.md`, Mermaid), and a test checks every route is in it.
- Our own small store (`.local/storm/pipeline.sqlite`, git-ignored) for photo results, findings
  and holds, since the runner gives each job its own thread.
- The write step puts findings, a timeline and masked photo ids on the adjuster's page
  (`tools/storm/report.py`), with stable finding ids.
- A rejected finding (`event_kind == "return"`) is routed to the step named in `payload["step"]`.
- `recursion_limit` 25 is set on the compiled graph, so it holds however the runner calls it.

## Done when

- [ ] Given RB-7801 queued with one photo event, when the runner runs it with the model off, then
      the job is `done` and `steps_ran` lists load, hold check, photo gate, reported part, photo
      facts, complete-file check, paper checks, history checks, instruction check, draft request,
      write findings, in that order. Test reads `steps_ran` from the final checkpoint.
- [ ] Given the same photo event queued twice, when the runner runs, then one job runs and the
      report has one copy of each finding.
- [ ] Given a finding rejected with a reason on the report page, when the `return` job runs, then
      `steps_ran` shows the step named in the payload ran and the other check steps did not.
- [ ] Given the graph, when it is printed, then every conditional edge in the code appears in the
      diagram (test compares the edge list with the drawing).
- [ ] Given two steps that both add findings, when the job runs, then both sets are kept (reducer
      test), and a rerun of one step replaces its own findings by id instead of adding copies.
- [ ] Given any finding text, then it contains no approve, deny, pay or similar decision words
      (same word list as Week 3).

## No case

- A decided claim (the adjuster already approved or denied it in the app) is not reviewed again:
  `steps_ran` ends after load, with a "decided, nothing to check" note.

## Failure case

- The write step crashes after writing two of five findings. On the runner's retry, it writes all
  five once: the report shows five findings, not seven (test crashes it on purpose).
- A step raises three times: the job is `failed` with the error, and the claim's page says "the
  background check couldn't finish; look at it by hand".

## Open

- Q for Frank: should a claim be checked again on a timed wake-up with nothing new (for example
  RB-7808, whose estimate only arrives on 5 Jan)? Working assumption: one wake-up a day, plain-code
  checks only, no model call.
