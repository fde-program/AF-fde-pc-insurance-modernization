# T27: A storm review that runs in the background, with every step on record

## User story

As Frank, I want each storm claim checked in the background whenever something new arrives, so
that my adjusters open a file that's already been looked over, and I can see which checks ran.

## Status

**Changed 29 Dec for Bea's email (two assistants); to Bea again Wed 30 Dec.** **Approved by Bea, 28 Dec.**

Draft, 27 Dec; Frank's answers folded in 28 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **3 hours**. Steps 1 to 3, 15, 16 and
18 in the [step list](../week4/step-list.md).

## Changed 29 Dec (Bea's two assistants)

Bea, 29 Dec 3:26 PM: "I can see what each assistant is for and what it costs a claim." Design: [two assistants](../week4/assistants.md).

- The graph keeps its plain-code steps in a fixed order. After them, a file the fixed checks can't
  settle goes to two new steps that run apart: `file_assistant` (T29, T37) and `review_assistant`
  (T31, with T35's look-ups). Each is a Haiku agent with its own read-only tools and a cap of 15
  look-ups. They never call each other; the adjuster's page is the only place their work meets.
- The printed graph (`docs/week4/storm-graph.md`) shows both steps and says in one line each what it
  is for, what it reads and what it can never read.
- Every file ends on the adjuster's desk ready to decide: what was found, where it came from, and
  the next message drafted (Bea's rule 8).

New done-when:

- [ ] *Partly: only the file assistant ran, ready, no ask, no flag, $0.0015; it made six look-ups in three or four calls, not three.* Given RB-7903 (a clean, short file), when the run finishes, then neither assistant ran or each
      stopped within three look-ups, and the file is ready with no ask and no flag.
- [ ] *Partly: the steps that ran, each call's tokens and why it stopped are kept; the look-ups in order are kept in the run but not yet shown on the page.* Given any claim, then the run's record lists which steps ran, each assistant's look-ups in
      order, and why it stopped (answered, handed to the adjuster, or the 15 look-up cap).

**Built 29 Dec:** the add-on files run through `app/storm_pipeline/assistants_graph.py` (fixed checks, then the two assistants as separate nodes, then the adjuster page); drawing and results in [results](../week4/assistant-results.md). Folding the pack into the main graph's load step: T36, 5 Jan.


## What changes

- A LangGraph graph, `app/storm_pipeline/graph.py`, run by the client's `JobRunner`, imported from
  `tools/storm/` by `scripts/storm_run.py` in the project's environment. One job per claim and
  event, as the runner keys them.
- Two more event keys, through the runner's generic `enqueue()`: `report:` + submission id (a
  claim's first job, so the 60 claims with no photos are checked too) and `paper:` + document id
  (a paper that arrives later, such as RB-7833's second INV-3105 on 13 Nov).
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

- [x] Given RB-7801 queued with one photo event, when the runner runs it with the model off, then
      the job is `done` and `steps_ran` is exactly `load`, `hold_check`, `photo_gate`,
      `reported_part`, `photo_facts`, `photo_look` (once per photo, marked not looked at, no call),
      `complete`, `paper_checks`, `history_checks`, `instruction_check`, `report_match`, `limits`,
      `request_draft`, `write_findings`, `send_request` (T37; with sending switched off in this test,
      it sends nothing). "Decided?" is an edge out of `load`, not a node. Test
      reads `steps_ran` from the final checkpoint. *Built: `tests/test_storm_graph.py::test_rb7801_photo_event_runs_every_step_in_order_with_the_model_off`.*
- [x] Given JVM-EV-262218 (RB-7833's second INV-3105) queued as a paper event, when it runs, then
      `steps_ran` includes `paper_checks` and the two-totals finding exists. The same paper queued
      twice is one job. *Built: `tests/test_storm_graph.py::test_a_late_paper_queues_a_check_and_finds_the_two_totals`.*
- [x] Given RB-7814 (no photos; loaded with `storm --practice`) queued with a `report:` event, then the job runs every check step
      and `photo_look` doesn't appear. *Built: `tests/test_storm_graph.py::test_a_claim_with_no_photos_runs_every_check_and_no_photo_look`.*
- [x] Given the same photo event queued twice, when the runner runs, then one job runs and the
      report has one copy of each finding. *Built: `tests/test_storm_graph.py::test_the_same_photo_event_twice_is_one_job_and_one_copy_of_each_finding`.*
- [x] Given a finding rejected with a reason on the report page, when the `return` job runs, then
      `steps_ran` shows the step named in the payload ran and the other check steps did not. *Built: `tests/test_storm_graph.py::test_a_return_job_runs_only_the_named_step`.*
- [x] Given the graph, when it is printed, then every conditional edge in the code appears in the
      diagram (test compares the edge list with the drawing). *Built: `tests/test_storm_graph.py::test_every_conditional_edge_is_in_the_printed_diagram`.*
- [x] Given two steps that both add findings, when the job runs, then both sets are kept (reducer
      test), and a rerun of one step replaces its own findings by id instead of adding copies. *Built: `tests/test_storm_graph.py::test_reducer_keeps_both_steps_and_a_rerun_replaces_by_id`.*
- [ ] *Partly: wake-ups are keyed once per claim per day and a wake-up re-uses saved photo looks with no new call (tests on RB-7802 and RB-7833), but no test runs RB-7808 and counts its calls.* Given RB-7808 with nothing new, when the day's wake-up job runs, then `steps_ran` shows the
      code checks and `photo_look` makes no model call (test counts calls). One wake-up a day only.
- [x] Given any finding text, then it contains no approve, deny, pay or similar decision words
      (`DECISION_WORDS`, as in Week 3). *Built: `tests/test_storm_graph.py::test_no_finding_on_the_first_12_has_decision_words_or_the_word_fraud`.*

## No case

- A decided claim (already decided in the app) is not reviewed again:
  `steps_ran` ends after load, with a "decided, nothing to check" note.

## Failure case

- The write step crashes after writing two of five findings. On the runner's retry, it writes all
  five once: the report shows five findings, not seven (test crashes it on purpose).
- A step raises three times: the job is `failed` with the error, and the claim's page says "the
  background check couldn't finish; look at it by hand".

## Answered

- Frank, 28 Dec: re-checking a claim with nothing new (for example RB-7808, whose estimate only
  arrives on 5 Jan) is our call. Recorded as a working assumption: one wake-up a day, code checks
  only, no model call.
