# T32: A reply mid-check keeps the work done, and a restart repeats nothing

## User story

As Frank, I want a customer's reply or a new photo to update the claim's check without throwing
away work already done, and a crash in the night to pick up where it stopped, so that we don't pay
twice or flag twice.

## Status

**Approved by Bea, 28 Dec.**

Draft, 27 Dec; Frank's answers folded in 28 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **1.5 hours**. "Restart" and "Reply"
sections of the [step list](../week4/step-list.md). The live photo drop in Friday's replay is T36; this ticket makes it safe.

## What changes

- A reply or photo is queued once (`job_runner.py enqueue --replies`, `--photo`). The runner takes
  one job at a time, so the running check finishes on the evidence it loaded.
- Each job records the evidence version it started from. Its findings go out marked with that
  version.
- The reply job reruns from `load`: the hold check, then every check. Only new photos reach the
  model.
- A request the reply answers is marked withdrawn if it hasn't been sent (T37); a sent one is
  never sent again.

## Done when

- [x] Given RB-7811's first job running and its reply (`RB-7811:after-1`, photo P25) queued during
      it, when both finish, then: the first job's `steps_ran` is complete, the reply job's
      `steps_ran` starts with `load`, `hold_check` and shows `photo_look` for P25 only, and the
      "too dark" draft is withdrawn. *Built: tests/test_storm_reply_restart.py::test_a_reply_during_the_first_job_runs_after_it_and_looks_at_p25_only.*
- [ ] *Partly: two replies for RB-7811 both run (test_a_claims_total_is_the_sum_of_its_calls_reruns_and_retries_included), but no test checks their order or that the second starts from the first's results.* Given two replies for one claim queued minutes apart, then two jobs run one after the other,
      in the order they arrived, and the second starts from the first one's results.
- [x] Given the same reply queued twice, then one job exists for it, and `steps_ran` for that job
      appears in one checkpoint thread only. *Built: tests/test_storm_reply_restart.py::test_the_same_reply_twice_is_one_job_on_one_thread.*
- [x] Given a job crashed on purpose after the photo look and before the write step, when the runner
      runs again, then the photo look is not repeated (model call count stays the same) and the
      write step runs once. *Built: tests/test_storm_reply_restart.py::test_a_crash_after_the_photo_look_repeats_no_call_and_counts_spend_once.*
- [x] Given the crash test, then the report has each finding once and the claim's spend is counted
      once. *Built: tests/test_storm_reply_restart.py::test_a_crash_after_the_photo_look_repeats_no_call_and_counts_spend_once.*
- [x] Given RB-7802's reply photo P05 (a neighbour's car plate, boxed in `masks.json`), when it is
      dropped in live, then `steps_ran` shows `photo_gate` before `photo_look`, the masked copy is
      what's looked at, and the plate area is black in it. *Built: tests/test_storm_reply_restart.py::test_p05_dropped_in_live_is_looked_at_only_as_the_masked_copy_with_the_plate_black.*

## No case

- A reply with no attachment and no new paper ("When does the money come?", RB-7801) reruns the
  code checks only. No model call; the text goes on the timeline for the adjuster.

## Failure case

- The process dies inside the write step: the runner's next run sees the worker gone, resumes the
  job, and the write step runs again from its start. Stable ids mean nothing doubles.

## Answered

- Frank, 28 Dec: two replies on one claim are our call. Recorded as a working assumption: each is
  its own job, checked one after the other.
- Frank, 28 Dec: a claim with nothing new is re-checked once a day, code checks only, no model
  call (T27).
