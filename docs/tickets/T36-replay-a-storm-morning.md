# T36: Replay a storm morning, with one photo dropped in live

## User story

As Frank, I want to watch a storm morning replayed through the new design, with one photo dropped
in while I watch, so that I can see files arrive, get checked in the background and land on the
adjuster's page before anyone opens them.

## Status

**Changed 29 Dec for Bea's email (two assistants); to Bea again Wed 30 Dec.** Draft, 27 Dec; Frank's answers folded in 28 Dec. Approved by Bea 28 Dec. Photo counts and costs
updated 29 Dec after Bea's T30 correction (photos now go to the model). Estimate: **2 hours**. In the pull
request due Thu 31 Dec at noon (Fri 1 Jan is a day off). Shown at the demo on Mon 4 Jan. Uses every step in the
[step list](../week4/step-list.md).

## Changed 29 Dec (Bea's two assistants)

Bea, 29 Dec 3:26 PM: "T36's storm morning can wait." Moved to Tue 5 Jan with real sending, reminders,
a full storm night and the side-by-side comparison of designs. For Thursday the run is the first 12
storm claims start to finish, then the 28 practice files (see T27 and T34).

## What changes

- `scripts/storm_replay.py` queues the first 12 claims' events in time order through the runner:
  each report (`report:` + submission id, by `received_on`), each paper (`paper:` + document id,
  by `arrives_on`), each customer reply (`reply:` + id) and one wake-up a day. Then it runs the
  queue and prints one line per job: claim, event, the nodes that ran, findings written, tokens.
- It stops before the live drop and waits. The live photo for Monday's storm morning (4 Jan) is
  RB-7811's siding photo P25, which answers the "too dark" request (our pick, Frank, 28 Dec).
  RB-7802's P05 (the car plate) stays covered by T32's tests. The replay holds back the reply that carries it, and dropping it
  queues that reply and its `photo:` job and runs them.
- `--also RB-7832` adds the safety case (it isn't in the first 12), so the replay shows it first
  on the storm lead's morning list (T31, T33).
- Then it prints the storm lead's morning list and opens the adjuster's page (`report.py render`,
  read-only) for the claims touched.
- Photos are checked as T30 says: code first (too dark, blurry, too small, same picture), then
  one look by Claude Haiku 5.5 through the gateway's Anthropic route for each photo that passed,
  and anything unclear goes to a person.
- Two ways to run it. Without `--model` (the default, and what the tests use) no photo goes to
  a model: photos that pass the code checks go to a person, so the replay costs nothing and
  always gives the same result. With `--model` and `LOSS_DESK_AI=anthropic` (the demo) the photos of the 12 claims get
  real looks: at most 28 photos at about $0.00015 each, so well under one cent (T34). Looks are
  kept by masked hash, so running the replay again pays nothing for photos already looked at.

## Done when

- [ ] *Partly: test_every_job_finishes_and_takes_the_route_for_its_event_kind proves this with the model off, but no test runs the same route check with a stand-in model.* Given a fresh store and the 12 claims loaded, when the replay runs, then every job is `done`
      or `waiting`, and each job's `steps_ran` matches the step list's order for its event kind
      (test with the model off, and again with a stand-in model).
- [x] Given the replay run twice, then the second run queues nothing new and writes no new findings. *Built: test_a_second_replay_queues_nothing_and_writes_no_new_findings.*
- [x] Given the live drop of P25 on RB-7811, then one new job runs, its `steps_ran` shows
      `photo_gate` before `photo_look` for P25 only, and the "too dark" request is withdrawn. *Built: test_the_live_drop_of_p25_runs_one_job_and_withdraws_the_too_dark_request.*
- [x] Given the replay run with `--also RB-7832`, then the morning list puts RB-7832 first and
      names every held claim with who holds it, since when and why. *Built: test_the_replay_script_prints_the_morning_list, test_safety_first_then_the_held_claim_then_the_rest.*
- [ ] *Partly: model off gives $0 (test_with_the_model_off_every_claim_is_zero_and_says_no_model_was_used) and a stand-in makes one call per passed photo (test_rb7811_dark_photo_by_code_then_two_calls_with_the_known_answers), but the report prices the fake run as Nova Lite, not Haiku 5.5, and has no per-photo line on who judged it.* Given the replay with the model off, then the report shows 0 photo calls and $0 for photos;
      with a stand-in model, it shows one call per photo that passed the code checks, priced at
      Haiku 5.5's rate. Either way each photo says whether code, the model or a person judged it.
- [x] Given the replay output, then it holds submission ids, node names, counts and tokens only:
      no name, address, narrative or message text. *Built: test_the_output_holds_ids_nodes_counts_and_tokens_only.*

## No case

- A photo dropped in for a claim that isn't loaded is refused with "claim not loaded", and nothing
  is queued.

## Failure case

- The process is stopped halfway through the replay. Run again, it picks up the queued jobs, and no
  finding is written twice (same check as T32).

## Answered

- Frank, 28 Dec: the live drop on Monday's storm morning (4 Jan) is RB-7811's siding photo P25, our
  pick, because it shows a file going from incomplete to complete.
