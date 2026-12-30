# T35: An adjuster can question a flagged claim (due Tue 5 Jan)

## User story

As an adjuster, I want to see why a claim was flagged and ask follow-up questions about it, then
reject the flag with a reason if it's wrong, so that I trust the flags and nothing is decided
without me.

## Status

**Changed 29 Dec for Bea's email (two assistants); to Bea again Wed 30 Dec.** **Approved by Bea, 28 Dec.**

Draft, 27 Dec. **Due Tue 5 Jan 2027**, not part of the 31 Dec pull request. Scoped now so Bea can
sign it with the rest. Estimate: **4 hours**. Step 19 in the [step list](../week4/step-list.md).

## Changed 29 Dec (Bea's two assistants)

Bea, 29 Dec 3:26 PM: "the second assistant can open older claims and papers by Thursday, not January
5. The adjuster's own questions can still wait." Design: [two assistants](../week4/assistants.md).

- **By Thu 31 Dec:** the look-up tools (`past_claims`, `open_past_claim`, `repair_records`,
  `policy_on_loss_date`) are built and used by the review assistant (T31), with the same rules as
  below: no status, reason or amount paid in the list; one older claim at a time with its reason;
  `coverage_view` for limits; `AS400-000000` never matched.
- **Still due Tue 5 Jan:** the adjuster asking their own questions, and rejecting a flag with a
  reason (Part 1's reject and Part 2's question box).

**Built 30 Dec (early):** the flag panel, reject-with-reason from the desk and the question box: `app/storm_pipeline/question_box.py` (panel, flag list, `QuestionBox` on the storm tool loop with five read-only tools) and `app/routes/storm_flags.py` (sign-in, form token, adjusters only; the reject writes the desk's audit log). The box's model is `app.state.storm_question_model`, None by default, so the box says the AI is off until one is set.

**Built 29 Dec:** `past_claims`, `open_past_claim` (reason first, one at a time, checked wording), `repair_records` and `policy_on_loss_date` (through `coverage_view`) are the review assistant's tools. The question box and reject-with-reason stay due 5 Jan.


## What changes

Part 1, plain code (built first):

- Each flag shows its rule, the values it compared, and the source paper or photo.
- The adjuster can reject it with a reason. Who rejected it comes from the app's sign-in, not from
  the name `report.py serve` was started with; who, when and why are kept. A rejected flag goes back to its step at most twice, then stays with the
  adjuster.

Part 2, the one agent (built on Week 3's claim agent):

- The adjuster asks a follow-up in plain words. The agent picks read-only tools: the claim's
  findings, its papers' fields, past claims on the policy, work records and maker notices.
- Tools return ids and fixed facts only. No name, address, narrative or paper body goes to the
  model. Who is asking comes from the sign-in.
- The past-claims tool returns claim number, date, cause and location group only: no status,
  decision reason, summary or amount paid. Any limit goes through `coverage_view` (generation 1 is
  cents; a limit of 0 is "not migrated", and claim 250902 uses the client's exact sentence).
  `AS400-000000` is never matched or returned as a reference.
- It has no tool that writes, sends or decides. Answers state facts and name their source.

## Done when

- [x] Given RB-7833's invoice flag, when the adjuster opens it, then the page shows both copies of
      INV-3105, both totals and the dates they arrived, and no model call is made for the panel
      (test counts calls). *Built: tests/test_storm_t35_question_box.py::test_rb7833_flag_panel_shows_both_copies_of_inv_3105_and_makes_no_model_call.*
- [x] Given the adjuster rejects the flag with "Glazier confirmed the second total by phone", then
      who, when and the reason are stored, and a `return` job's `steps_ran` shows `paper_checks` and `write_findings` only. *Built: tests/test_storm_t35_question_box.py::test_reject_from_the_desk_keeps_who_when_why_and_the_return_job_reruns_paper_checks (who is the signed-in adjuster, a typed name is ignored; apart from the runner's own `load`, `hold_check` and `send_request`, the job ran `paper_checks` and `write_findings` only).*
- [x] Given a fake model that asks for the past claims tool, when the adjuster asks "any past claim
      on this roof?" for RB-7812, then the tool-call list shows `past_claims` ran once and the answer
      names JVM-CL-260630 with its date, and no status word. *Built: tests/test_storm_t35_question_box.py::test_any_past_claim_on_this_roof_runs_past_claims_once_and_names_260630_with_no_status.*
- [x] Given a fake model that asks for a tool that doesn't exist or for another claim, then it is
      refused and nothing is read (like Week 3's T17 test). *Built: tests/test_storm_t35_question_box.py::test_an_unknown_tool_or_another_claim_is_refused_and_nothing_is_read (and the review assistant's: tests/test_storm_box_tests_b.py::test_the_review_assistant_refuses_an_unknown_tool_and_reads_nothing).*
- [x] Given any answer, then `DECISION_WORDS` finds nothing in it and it has no policyholder detail
      (test checks the tool results the model saw, too). *Built: tests/test_storm_t35_question_box.py::test_tool_results_the_model_saw_hold_no_policyholder_detail_and_the_answer_passes, ::test_an_answer_with_decision_status_or_personal_words_is_withheld, ::test_a_question_with_the_policyholders_name_never_reaches_the_model.*
- [x] Given RB-7804's policy, when the past-claims tool runs, then claim 250902 shows its limit as
      not migrated with the client's sentence, never $0, and no `AS400-000000` reference. *Built: tests/test_storm_box_tests_b.py::test_past_claims_tool_says_250902s_limit_never_came_over_never_0_and_no_as400 (and the policy tool: ::test_policy_tool_on_250902s_frozen_snapshot_says_the_clients_exact_sentence).*

## No case

- A claim with no flags shows "nothing flagged" and offers no questions.

## Failure case

- No model, or the budget used up: Part 1 still works, and the question box says why it's off.

## Open

- Q for Bea: should edits to a finding and repeat findings across reruns be part of this week, or
  of 5 Jan? Working assumption: edits use `report.py` as it is this week; repeat-finding rules wait
  for 5 Jan.
