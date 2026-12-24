# T3: Summarise a claim and answer questions about it

## User story

As a claim supervisor, I want a short summary of a claim's evidence and answers to my questions, so that I can sort the morning queue without reading every note.

## Working assumption (open)

Dana asked on 24 Dec for a working assumption in each ticket, marked open. These hold until
she answers; none is a decision.

- Question 3 (the targets): we assume they are right as written: both routes agree on at least
  four of five claims, and the summary route takes no more than half the time. Nothing is timed
  until a supervisor's hour is given (question 4).
- Question 1 (notes to the AI service): taken as no, so AI summaries stay off and the check uses
  the search and its links.

## Status

Update 23 Dec: the five made-up storm claims and the reading-time check kit are written
([reading-time-check.md](../reading-time-check.md)). The check itself hasn't run: it needs Dana's
answer to question 3 and a supervisor's hour (question 4). Still 11 of 17.

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Re-checked box by box on 22 Dec 2026: 11 of 17 done; the open boxes say why.

Status on 9 Dec: In progress. The summary prompt, its output check and the claim 250902 wording are built and tested on Amazon Nova Lite. The supervisor page, questions and the reading-time check are not built yet.

Pull requests:

- [PR #7](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/7): evidence summary prompt v2 and output check (open, into dev)
- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)

## Background

This is the "show me something quick" part. A supervisor opens a claim and sees a short summary
of its evidence, then asks questions in plain English and gets short answers. Everything points
back to the evidence. If it works, they can sort the morning queue without reading every note end
to end.

## Done when

- [x] Anyone whose role is allowed to use it can open a claim, open or decided, see its summary
      and type a question about it. (Which roles is question 7 in the README.) (adjusters only,
      the default here; app/routes/web.py; tests/test_claim_summary.py,
      tests/test_claim_summary_search.py)
- [x] The summary and answers come only from that claim's evidence notes and the coverage copied
      onto the claim when it was opened, not the policy's current coverage, which can change.
      Nothing leaks in from other claims. (app/modernization/claim_summary.py reads the claim's
      coverage_snapshot; the note search is claim-scoped, tests/test_t4_evidence_search.py::test_never_returns_a_note_from_another_claim)
- [x] Every summary and answer, apart from the fixed reply about decisions below, shows links to
      what it was based on, always on screen: (all three sub-boxes below are done)
  - [x] links to the evidence notes it used (tests/test_claim_summary.py, labelled summary
        links every cited note; note search lists links)
  - [x] a link to the claim's coverage section when the answer is about coverage (coverage
        questions link to #coverage; app/modernization/claim_summary.py `search_notes`;
        tests/test_carry_forward_week1.py)
  - [x] a list of the notes it searched when it found nothing (claim page: "No note matches
        that question. Every note is listed below.")
- [x] If the evidence doesn't cover the question, it says so instead of making something up.
      (note search says "No note matches"; summaries outside the evidence are held back by
      check_output, tests/test_claim_summary.py)
- [x] If a limit or deductible is missing, the summary and any answer about it say so plainly and
      never guess. For claim 250902 they say "The dwelling limit never came over from the old
      system, so it can't be shown." and "The deductible never came over from the old system, so it
      can't be shown." No amount appears: not $0, not a figure from another coverage line or the
      policy, and not an estimate. The wording never suggests whether the loss is or isn't covered.
      These lines come straight from the claim's coverage, so they work even when the AI is
      unavailable. (tests/test_claim_summary.py, claim 250902 in every outcome, AI off
      included)
- [x] It doesn't summarise or explain the claim's status or decision. Asked about them, it says
      "Decisions are recorded on the claim page by the adjuster." Nothing it writes says approve,
      deny, pay or anything that sounds like a decision. (tests/test_claim_summary_search.py,
      fixed reply; tests/test_claim_summary.py, decision wording held back)
- [x] Every summary and answer says whether the AI wrote it, so a supervisor can always tell
      when it didn't. AI-written ones also show which AI model wrote it and roughly what it cost.
      (app/templates/claim_detail.html shows model and cost; tests/test_claim_summary.py)
- [x] Using it never changes the claim, its evidence or its status. (tests/test_claim_summary.py,
      test_summary_never_writes)
- [ ] **Reading-time check.** We write five made-up open storm claims, each with eight to twelve
      evidence notes. For each claim, a supervisor first decides what the claim needs next and how
      urgent it is from the summary and its links alone, and writes that down. Then they read
      every note and decide again. We time both. (Doing the summary first means the full read
      benefits from already knowing the claim, so any time saved is, if anything, understated. It
      also makes the same call likelier the second time, so agreement is a weak signal on its
      own.) (Claims and kit ready: five storm claims with 8 to 12 notes each in
      fixtures/storm_claims/storm_claims.json, kept out of the start-up data so no local desk
      is wiped; steps and sheet in [reading-time-check.md](../reading-time-check.md);
      `scripts.load_storm_claims` and `scripts.score_reading_time`;
      tests/test_t3_storm_claims.py. Not timed yet. Waiting on Dana: question 3 / a
      supervisor's hour)
  - [ ] Same call on at least four of the five claims. (Waiting on Dana: question 3 / a
        supervisor's hour; the sheet and scorer are ready)
  - [ ] The summary route takes no more than half the full-read time in total. (Waiting on
        Dana: question 3 / a supervisor's hour; the sheet and scorer are ready)
  - [ ] Dana has confirmed both targets beforehand (question 3 in the README), and we write down
        both times and every miss. (Waiting on Dana: question 3)
  - [ ] We present the result as a first sign, not proof. A fair trial needs several supervisors
        on real claims after a wind event, which we'd propose after Friday. (Waiting on Dana:
        question 3 / a supervisor's hour; no result to present yet. The scorer prints it as a
        first sign, not proof)
- [ ] We've shown it to Dana live on at least three claims: two open ones and claim 250902.
      (Waiting on Dana's next live session: only 250902 was shown live on 14 Dec. Planned for
      Monday 28 Dec with 260014, 260015 and 250902)

If the answer to question 1 or 2 is no, there are no AI-written summaries or answers, and the
boxes above apply to what's left: the evidence search with its links, the missing-limit lines
and the fixed reply about decisions. The reading-time check then times a supervisor using the
search and its links against reading every note, with the same targets.

## Not in this ticket

Summaries across many claims at once, ranking the queue, or any buttons that take action
(assign, approve, change status).

## Pointers

Build on `ModelGateway` and `EvidenceRetriever` in `app/modernization/` instead of working around
them. Don't connect the live model until T5 to T8 are done and Dana has said yes to questions 1
and 2; real claims also need a yes to question 9.
Read coverage from the claim's `coverage_snapshot_json` through `coverage_view`; a line with
`amount_usd is None` is the missing-figure case. The storm claims go in a new fixture file, are
fictional, and don't change the existing seed. If no role is chosen, gate on the adjuster role.
