# Week 4 design: the storm review, one defense line per choice

Status: built on branch `week4-storm`, 27 Dec 2026. The graph as the code has it:
[storm-graph.md](storm-graph.md). Steps and marks: [step list](step-list.md). Cost figures:
[storm-cost.md](storm-cost.md). Photo look evaluation: [photo-look-evaluation.md](photo-look-evaluation.md).

Each line reads: **choice** / client fact / ruled out / cost / guard.

## Shape

- **A fixed LangGraph graph, no agent overnight.** / Frank: each file complete and anything odd
  flagged before an adjuster opens it; the steps and their order are known. / An agent choosing
  tools per claim (routes would live in a model's reply). / 16 nodes, all plain code but one. /
  Every route is an edge or conditional edge, printed to `storm-graph.md`; a test fails if the
  drawing and the code disagree (`tests/test_storm_graph.py`).
- **Run by the client's `JobRunner`, imported, not edited.** / "All working in the background";
  the pack's runner already queues once, checkpoints each step and caps spend per claim. / Our
  own queue. / `scripts/storm_run.py` and `app/storm_pipeline/runner.py`, about 60 lines. / The
  runner's tests still pass untouched; our tests drive the real runner, not a stub.
- **Two more event keys, `report:` and `paper:`.** / RB-7833's second INV-3105 arrives 13 Nov;
  60 of 100 claims have no photos. / Waiting for a timed wake-up to notice a paper. / Two
  helpers in `events.py` over the runner's generic `enqueue()`. / `UNIQUE(claim, event_key)`:
  the same paper twice is one job (test).
- **Our own store (`.local/storm/pipeline.sqlite`).** / The runner gives each job its own
  thread; photo looks, holds, drafts and evidence must survive across jobs. / Keeping them in
  graph state (lost between jobs). / One small SQLite file. / The hold log and call log are
  append-only; the store never touches the desk's database.

## State and what each step sees

- **TypedDict state with reducers on every shared key** (`steps_ran` add, `findings` and
  `photo_looks` by id). / Several checks add findings; a rerun must replace, not copy. / Plain
  overwrite (a rerun loses or doubles findings). / None. / Reducer test; rerun test gives the
  same ids and no copies on the page.
- **No name, address, narrative, paper body, reply text, path or photo bytes in the state.** /
  Security engineer: nothing a customer didn't mean to send reaches a model; CLAUDE.md. /
  Passing paper text to later steps. / Text is read once in `facts.py` for a pattern or a part
  label and dropped. / A test walks every checkpoint for bytes and photo paths; the runner input
  is stripped of reply text (`events.clean_input`).
- **The draft step reads a `RequestView` only** (`submission_id`, `missing`). / It is the only
  step that writes words for a customer. / Giving it the whole state. / None. / LangGraph
  `input_schema`; a test fails if it is handed any other key.

## Model steps

- **One structured-output call per photo, fixed labels, cheap model (Nova Lite).** / Adjusters
  chase photos that don't show the damage; pixels need a model, the answer is a fixed set. / An
  agent that "investigates" a photo. / About $0.0001 per photo at list price (estimate). / Reply
  must be exactly the four labels, or it is discarded and the photo is "not looked at by the AI"
  (test). The prompt holds the part label and the masked bytes only (test).
- **Darkness by code first.** / RB-7811's P24 is too dark (mean brightness 35.6; the next
  darkest of 83 is 68.9). / Paying a model to say "too dark". / Pillow 13.0.0 added. / Cutoff
  50 on the masked copy, P24 caught with no call (test).
- **Unclear goes to a person; no second look on a stronger model.** / Frank hasn't named that
  model or its price (now backlog). / A second call. / $0. / "Needs a person" finding and no
  second call (test). A label the model gets right on fewer than 9 in 10 known photos is treated
  as unclear (`photo_trust.json`, written only by a live evaluation run).
- **A no-model path for every model step.** / The suite must run with no key and no network. /
  Skipping the step. / None. / With the model off each photo is "not looked at by the AI; the
  adjuster looks" and every code check still runs (tests use it throughout).

## Limits and side effects

- **Fan-out with `Send`, `max_concurrency` 4, 4 photos per run.** / The files have 1 to 4
  photos per claim. / Unbounded fan-out. / The rest wait or go to a person. / Set on the
  compiled graph with `recursion_limit` 25 so they hold when the runner invokes it; a test
  counts at most 4 calls in flight.
- **Pre-call token rule, 20,000 per claim.** / Finance wants a budget per claim. / "Used <
  cap" (a 15,000-token call would still start a second one). / None. / Before each call: used
  plus in-flight plus the larger of 2,000 and the biggest call so far must stay under 20,000,
  else "needs a person: over budget". Calls already in flight when the cap is crossed finish
  (the runner's own rule); no later call starts (tests at concurrency 1 and across jobs).
- **Retries only on reads.** / Day 3: retry only reads. / Retrying writes. / Each model try is
  counted as spend, timeouts included. / `load` has a `RetryPolicy` (2 tries, desk locked); the
  photo look tries twice on slow/throttled errors and re-checks the budget first; the write and
  draft steps have none and are safe to repeat (stable ids, keyed drafts; crash test writes each
  finding once).
- **Holds in our own table, lifted only by the setter, through the sign-in.** / T33. / A typed
  name. / Two POST routes behind `app/auth.py` (adjuster role, form token). / A refused lift is
  logged with who and when; an unreadable holds store means held (tests).

## Flags

- **All flags are plain code with a stable id and a source.** / Principal engineer: if a normal
  function can do it, it isn't a worker. / A model judging papers. / $0. / One test per T31 row,
  each naming the node in `steps_ran`.
- **History from the desk's own claims table.** / RB-7804's policy has open claim JVM-CL-260016
  the day before the storm. / `past_claims.jsonl` alone. / One read-only query. / Number, date,
  cause and location group only: no status word, reason, amount, summary or legacy reference;
  coverage is never read (so claim 250902 is never shown as $0).
- **Findings state facts.** / Only an adjuster decides. / Model-written summaries. / None. /
  Every text passes `DECISION_WORDS` and has no "fraud" before it is written; instruction-like
  text is named by document id, never quoted.

## What one storm claim costs

From [storm-cost.md](storm-cost.md), **measured on a fake run**: the 12-claim replay plus both
RB-7811 replies, with a fake model reporting a fixed 1,800 tokens in and 100 out per call (the
T34 estimate), priced at Nova Lite list prices ($0.06 / $0.24 per million).

- 29 photo calls across the 12 claims: **$0.0038 in all, about $0.0003 per claim**; reruns (reply,
  paper and wake-up jobs) cost nothing more, because photo looks are cached by masked hash.
- **Estimated** for the storm at that average: about **$0.03 for 100 claims**. Claims with no
  photos cost $0.
- **Worst case at the 20,000-token cap**: $0.0048 per claim, $0.48 for 100 claims. That cap is
  what finance budgets against.
- Not yet measured with the real model: the real run (by hand, within the day's budget) replaces
  these numbers and the "cheap model only" column.
