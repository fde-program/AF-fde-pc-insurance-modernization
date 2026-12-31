# T33: Holds only the setter lifts, and limits that send odd cases to a person

## User story

As Frank, I want an adjuster to be able to stop the background work on a claim, and only that
adjuster to restart it, and I want a claim that eats too much time or money sent to a person, so
that nothing runs away in the night.

## Status

**Approved by Bea, 28 Dec.**

Draft, 27 Dec; Frank's answers folded in 28 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **2 hours**. "Holds" and "Limits" in
the [step list](../week4/step-list.md).

## What changes

- A holds table in our own store, with an append-only log: who set it, when, why; who lifted it,
  when. A lift by anyone but the setter is refused and logged.
- Where it's done: an adjuster sets and lifts a hold on a small app page,
  `POST /storm/claims/{submission}/hold` and `/release`, behind `app/auth.py` (adjuster role and
  form token), calling `app/storm_pipeline/holds.py`. Who is acting comes from the sign-in, never
  from what is typed. A storm lead's `retry` of a capped claim and the "model off for every claim"
  switch go through the same page, with who and when logged.
- A hold stays until the adjuster who set it lifts it, so a held claim can wait over the holidays
  (Frank, 28 Dec). The storm lead's morning list says plainly that the claim is held and who has to
  lift it.
- Model off for every claim: a storm lead can switch the model off for all claims. The no-model
  path then runs; the switch and who flipped it are logged.
- Limits (working assumptions, Frank, 28 Dec: our call): 4 photos per claim per run, 1 model call per photo (plus one retry on a timeout), 20,000 tokens per claim counted in
  the state (the runner's `--cap-tokens` set the same), `recursion_limit` 25, one runner at a time
  with photo looks fanned out at `max_concurrency` 4.
- Before every model call (and before a retry) the graph checks the claim's tokens: if tokens used
  plus the largest call so far (2,000 before the first call) would pass 20,000, the call is not
  made. Over budget: no more calls, a "needs a person" finding.
- The add-on files' two assistants (Bea, 29 Dec) came after these limits. They share one cap per
  claim, checked the same way before every call (both assistants and the worry step together):
  **150,000 tokens** (Harold Chen, finance, 30 Dec: a file at the cap costs about 2 cents at the
  measured mix, inside Frank's "a few cents at most", and the largest file recorded, about
  119,000, still fits). It was 260,000 earlier that day; Bea had no number of her own, and what
  matters to her is that a file at the cap goes to a person marked over the limit. One
  review alone has used about 119,000, so 20,000 would stop almost every note before it's written.
  The cap counts one run of a file: a rerun after a restart starts a fresh cap (the assistants
  aren't on the job runner yet, T36), so one file can cost at most about 2 cents more that night.

## Done when

- [x] Given an adjuster's hold on RB-7804, when a photo for RB-7804 is queued and run, then
      `steps_ran` ends at the hold check and no model call is made. *Built: tests/test_storm_holds_limits.py::test_a_held_claim_stops_at_the_hold_check_with_no_call.*
- [x] Given Eli's hold on RB-7804, when the morning list is printed, then RB-7804's line says
      "held by Eli; only Eli can lift it", and the claim is not shown as checked. *Built: tests/test_storm_morning_list.py::test_safety_first_then_the_held_claim_then_the_rest, ::test_only_the_setter_lifts_and_the_list_still_says_who.*
- [x] Given another adjuster tries to lift that hold, then it is refused, the hold stays, and the
      log has the refused attempt with who and when. *Built: tests/test_storm_holds_limits.py::test_another_adjuster_cant_lift_it_and_the_attempt_is_logged.*
- [x] Given the setter lifts it, then the next job runs in full and the log has the lift. *Built: tests/test_storm_holds_limits.py::test_the_setter_lifts_it_and_the_next_job_runs_in_full.*
- [x] Given a claim with 5 photos (test fixture), then `steps_ran` shows `photo_look` 4 times and
      `limits`, and the fifth is listed for a person with no call made. *Built: tests/test_storm_holds_limits.py::test_five_photos_give_four_looks_and_the_fifth_goes_to_a_person.*
- [ ] *Partly: the first call is made, the second photo isn't sent, `limits` then `needs_person` and the over-budget finding are tested (test_over_budget_the_second_photo_is_not_sent). For the assistants, the shared cap and the claim-level "over the limit, needs a person" line are built (tests/test_storm_claim_token_cap.py); the photo graph's claim-level mark isn't.* Given a fake model that reports 15,000 tokens per call, when a claim with 2 photos runs, then
      the first call is made (2,000 estimated is under the cap), the second photo is not sent
      (15,000 + 15,000 would pass 20,000), `steps_ran` shows `limits` then `needs_person`, and the claim has
      a "needs a person: over budget" finding, and the claim is marked "over the limit, needs a
      person".
- [x] Given a graph made to loop (test only), then it stops at the recursion limit and the claim
      gets a "needs a person" finding, not a crash. *Built: tests/test_storm_holds_limits.py::test_a_loop_stops_at_the_recursion_limit_and_the_claim_goes_to_a_person.*
- [x] Given a hold on RB-7811 and its reply queued, then the reply job's `steps_ran` ends at
      `hold_check` with no model call. *Built: tests/test_storm_holds_limits.py::test_a_held_claims_reply_job_stops_at_the_hold_check_too.*
- [x] Given a request to set or lift a hold with no sign-in or a bad form token, then nothing
      changes and nothing is logged; a signed-in non-adjuster is refused. *Built: tests/test_storm_holds_limits.py::test_no_sign_in_or_a_bad_token_changes_nothing_and_logs_nothing.*
- [x] Given a storm lead switches the model off, then the next job's `steps_ran` shows
      `photo_look` with no model call, and the log has who and when. *Built: tests/test_storm_holds_limits.py::test_the_model_switch_makes_photo_look_call_nothing_and_is_logged. The switch also stops both assistants, the worry step and the question box (a switch that can't be read counts as off): tests/test_storm_model_switch_assistants.py.*
- [x] Given 6 photo looks fanned out, then at most 4 run at once (test counts in-flight calls). *Built: tests/test_storm_holds_limits.py::test_at_most_four_looks_are_in_flight.*

## No case

- A storm lead can't lift an adjuster's hold. They can only `retry` a claim the budget stopped,
  and that is logged.

## Failure case

- The holds store can't be read: the job treats the claim as held, makes no model call and says
  so. It never runs a claim it can't check for a hold.

## Answered

- Frank, 28 Dec: a hold stays until the adjuster who set it lifts it; a held claim can wait over
  the holidays. The morning list must say plainly that the claim is held and who has to lift it.
- Frank, 28 Dec: the limits are our call, recorded as working assumptions: 20,000 tokens per claim,
  4 photos per run, 1 model call per photo. Over that, the claim is marked "over the limit, needs a
  person".
