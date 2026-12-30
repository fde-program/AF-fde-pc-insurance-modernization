# T38: Read the policy as it stood on the day of the loss

## User story

As Dana, I want each storm claim's policy read as it stood on the day of the loss, and checked
again whenever something new arrives, so that a later change to the policy doesn't change what
applies to the claim.

## Status

**Approved by Bea, 28 Dec.**

Draft, 28 Dec; Frank's answers folded in the same day. New from Dana's Week 4 email (28 Dec): "the policy has to be read as it stood on the
day of the loss." To Bea for sign-off. Estimate: **1 hour**. Step 2 in the
[step list](../week4/step-list.md).

## What we found (28 Dec)

- All 100 storm reports have the loss date 29 Oct 2026 (`dtIncident` 10292026). A claim's
  `created_at` is the moment we ran the replay, so it must never be used as the loss date.
- RB-7804's policy (JVM-HO-19307) was cancelled by Polaris extract 0043 the day after the storm.
  The v1 bridge checks today's mirror, not the loss date, so it refuses RB-7804 with `NOPOLICY`
  even though the policy was in force on 29 Oct. The pack's own message says to ask the client.
- Week 2 already picks the policy document in force on the loss date
  (`document_in_force`, Gareth, 14 Dec).

## What changes

- The `load` step reads the loss date from the report (`dtIncident`), and the date reported from
  `received_on` in `intake.jsonl`. Never `created_at`.
- Coverage is read only through `coverage_view`, from the claim's frozen snapshot. Policy wording
  comes from the Week 2 search with the loss date, so the version in force on 29 Oct is cited.
- On every job (reply, photo, paper, wake-up) `load` reads this again. If the mirror has changed
  since the claim was made, the claim keeps its snapshot, and a `policy_note` says "the mirror
  changed on {date}; this claim uses the policy as it stood on 29 Oct".
- A report the bridge refused because the policy changed after the loss date (RB-7804) is listed
  for a person with that reason, because a loss report can never be lost (Frank, 28 Dec). The
  bridge contract and the surge replay's acknowledgements stay as they are (Frank, 28 Dec).
- Checking the loss date this way is a working assumption (Frank, 28 Dec).

## Done when

- [x] Given RB-7802 replayed today, when `load` runs, then the state's loss date is 2026-10-29 and
      the received date is 2026-10-30, whatever `created_at` says (test sets a different clock). *Built: test_the_loss_date_comes_from_the_report_never_created_at.*
- [x] Given RB-7802, then the cited policy document is the one in force on 29 Oct, and `steps_ran`
      shows `load` used the Week 2 lookup with that date. *Built: test_the_cited_policy_document_is_the_one_in_force_on_the_loss_date (the state names the lookup and the date).*
- [x] Given a mirror change to RB-7802's policy after the claim was made, when a reply job runs,
      then the coverage the job reads is the frozen snapshot, `steps_ran` shows `load`, and a
      "mirror changed" note is written once (same id on every rerun). *Built: test_a_later_mirror_change_keeps_the_snapshot_and_notes_it_once.*
- [x] Given RB-7804 refused with `NOPOLICY` after extract 0043, then it is listed for a person
      with "policy cancelled after the loss date; the bridge checks today's mirror", and no
      request is sent to the customer. *Built: test_rb7804_refused_after_extract_0043_is_listed_for_a_person_and_nothing_is_sent.*
- [ ] *Partly: the pinned v1 bridge tests in tests/test_fnol_v1.py still pass, but no test replays the surge and compares its acknowledgements before and after.* Given the surge replay, then its acknowledgements and the v1 bridge's replies are the same as
      before this ticket (test compares them).
- [x] Given a generation-1 snapshot with a limit of 0, then it shows as not migrated, never $0. *Built: test_a_generation_1_limit_of_0_reads_as_not_migrated.*

## No case

- A policy that wasn't in force on the loss date (none in the 100, a test fixture) gets a
  `policy_note` for the adjuster. It is never called "not covered"; only the adjuster decides.

## Failure case

- No document in force on the loss date: say so and cite nothing, as Week 2 does. The other checks
  still run.

## Answered

- Frank, 28 Dec: the bridge contract and the surge replay's acknowledgements stay as they are.
  Checking the loss date is a working assumption. RB-7804 (policy cancelled the day after the
  storm) is listed for a person, because a loss report can never be lost.
