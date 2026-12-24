# Week 3 tickets: the next-request assistant

Dana's ask (21 December 2026): adjusters lose time comparing coverage, evidence and claim status
by hand to find the one item still missing. Build an assistant that spots the gap and drafts the
next-step note. It suggests and the adjuster decides: it never approves or denies a claim, never
gives itself more access than it started with, and shows what it looked at. Tickets go to Luis
Ortega; the pull request is due Thursday 24 December at noon; walkthrough the following Monday.
T18 to T20 come from the client feedback at the 21 December demo. Workflow, failure paths and
cost: [next-request-workflow.md](../next-request-workflow.md).

| Ticket | What it is | Luis's verdict | Status (24 Dec) |
| --- | --- | --- | --- |
| T13 | [What's really missing on today's claims?](T13-what-is-missing-today.md) | Approved (21 Dec, after fixes) | Done |
| T14 | [Find the one missing item, with rules, not the model](T14-find-the-missing-item.md) | Approved (21 Dec) | Done |
| T15 | [Draft the next-step note](T15-draft-the-next-step-note.md) | Approved (21 Dec, after fixes) | Done |
| T16 | [Show what it looked at](T16-show-what-it-looked-at.md) | Approved (21 Dec) | Done |
| T17 | [Suggests only, never more access](T17-suggests-only-no-extra-access.md) | Approved (21 Dec, after fixes) | Done |
| T18 | [A missing limit tells the adjuster what to do next](T18-missing-limit-alert.md) | Approved (21 Dec, after fixes) | Done |
| T19 | [Say why there's no AI summary](T19-why-no-ai-summary.md) | Approved (21 Dec) | Done |
| T20 | [A calm layout for adjusters](T20-calm-layout.md) | Approved (21 Dec) | Done |
| T21 | [Prove it finds the right gap](T21-prove-it-finds-the-gap.md) | Approved (21 Dec, after fixes) | Waiting on Dana's go-ahead for the live run |
| T22 | [Record a turned-down draft for the auditors](T22-record-a-turned-down-draft.md) | Approved (22 Dec) | Done (#53, #54, #55) |
| T23 | [Say why a draft was turned down, in one click](T23-say-why-a-draft-was-turned-down.md) | Approved (22 Dec, changes 23 Dec) | Done (Nadia checked the note, 23 Dec) |
| T24 | [Trace a refused attempt to turn a draft down](T24-trace-a-refused-attempt.md) | Approved (23 Dec) | Back with Luis for the 24 Dec change; to build after Week 3; asked by Kwame |
| T25 | [Record who opened which claim](T25-record-who-opened-which-claim.md) | Approved (23 Dec) | Back with Luis for the 24 Dec change; to build after Week 3; asked by Dana |

# Week 2 tickets: finding the right policy wording

Dana's ask (14 December 2026): adjusters search the same policy twice because callers and policies
use different words. Make finding the right part of a claim's policy less painful, and show how we
know it's finding the right thing. Tickets go to Tomás Reyes for approval by Tuesday 15 December;
the pull request to main is due Friday 18 December at noon.

| Ticket | What it is | Tomás's verdict | Status (15 Dec) |
| --- | --- | --- | --- |
| T9 | [What's really in the policy library?](T9-policy-library-reality-check.md) | Approved (14 Dec) | Done, in [#29](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/29) |
| T10 | [Find the policy wording in the caller's words](T10-search-by-meaning.md) | Approved (14 Dec) | Done, in [#29](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/29) |
| T11 | [Every answer opens the exact passage](T11-cite-the-exact-passage.md) | Approved (14 Dec) | Done, in [#29](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/29) |
| T12 | [Prove it finds the right thing, misses included](T12-prove-it-finds-the-right-thing.md) | Approved (15 Dec) | Done, in [#29](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/29) |

What we checked before writing these (14 December):

- The contractor's three test questions are about claim evidence notes, not policy documents.
  Nothing runs them, and the reworded one fails on today's search.
- Polaris holds the policy records, but the policy documents aren't searchable in the desk yet.
  One policy in the latest extract has no document, two older claims carry pre-January coverage,
  and one policy was amended after a claim's loss date. Details in T9.
- Gareth confirmed an answer must use the document version in force on the loss date.

Open questions: Agnes Mulvaney on the 2023 and 2024 documents and JVM-HO-22118 (asked 14
December). Dana's questions 1 and 9 from Week 1 still stand: nothing from the made-up claims goes
to an AI service until she answers.

# Week 1 tickets: Juniper Vale Loss Desk

These are the Week 1 tickets for Dana Whitfield's request (quoted in full at the end of this
page). Each ticket has a user story, a "Done when" checklist and its current status.

**Sign-off:** Dana's sign-off on tickets is her verdict on each one by email (and in the
workspace's ticket reviews). As of Thursday 10 December 2026:

- **Approved:** all eight, T1 to T8.
- Questions 1 and 9 are still waiting on Dana, so nothing is built on them. T6's item about
  sending notes to the AI service stays on hold until question 1 is answered.

Questions 1, 3 and 4 are waiting on Dana, and nothing is built on them. The tickets are in
[PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8), which replaces
PR #4.

**Pull request to main:** [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15), due Friday 11 December 2026 at noon.

**Demo:** Monday 14 December 2026, 10:30, where Dana reviews #15. Everything in the demo uses made-up claims only.

| Ticket | What it is | Dana's verdict | Status (22 Dec) | Pull requests |
| --- | --- | --- | --- | --- |
| T1 | [Honest read of the system](T1-system-read.md) | Approved | 6 of 7 boxes done | [#10](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/10) |
| T2 | [How complete is the migrated data?](T2-data-reality-check.md) | Approved | 11 of 11 boxes done | [#43](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/43), [#72](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/72) |
| T3 | [Summarise a claim and answer questions about it](T3-claim-question-demo.md) | Approved | 11 of 17 boxes done (storm claims and reading-time kit ready; the check waits on Dana: question 3 and a supervisor's hour) | [#7](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/7), [#9](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/9), [#73](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/73) |
| T4 | [Find the right evidence notes](T4-find-the-right-evidence.md), with **your Friday checklist** | Approved | 9 of 16 boxes done (the 7 open are your Friday checklist) | [#43](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/43), [#73](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/73) |
| T5 | [Don't get in the desk's way](T5-keep-the-desk-running.md) | Approved | 13 of 13 boxes done | [#9](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/9) |
| T6 | [Privacy and safety guardrails](T6-safety-and-privacy.md) | Approved | 8 of 11 boxes done | [#7](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/7), [#9](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/9) |
| T7 | [Keep the AI service key out of the code](T7-model-key-out-of-code.md) | Approved | Done (7 of 7) | [#1](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/1) (merged) |
| T8 | [Tests run without a network](T8-tests-without-network.md) | Approved | 6 of 6 boxes done | [#7](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/7), [#9](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/9) |

Verdicts are as of Thursday 10 December 2026. Update 18 December: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Update 22 December: every checklist was re-checked box by box and the buildable boxes finished in [#43](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/43); the Status column shows the result, and each ticket says why its open boxes are open. A ticket is done only when every box in its
checklist is ticked and all automated checks pass.

## What we need from you

**This week** (question 5 is the most urgent)

1. **By 5 pm Wednesday 9 December:** for Friday only, may we send the made-up claims' evidence notes
   to the AI service, with names, addresses and contact details removed? Nothing real is
   involved.
2. **By 5 pm Wednesday 9 December:** the AI service costs money. The expected cost of the demo and a
   suggested daily spending cap are in the [cost estimate](../cost-estimate.md): about $20 in
   total, a $20 daily cap and a hard stop at $50. Nothing is spent until you agree.
3. **By 5 pm Wednesday 9 December:** are these the right targets? A supervisor decides what each
   claim needs next and how urgent it is, once from the summary and once from reading every note.
   We'd call it a success if both agree on at least four of five claims and the summary route takes
   no more than half the time.
4. **One supervisor for one hour on Thursday 10 December**, for that check. We suggest 2 to 3 pm,
   after the morning hand-out; any time works.
5. **As soon as you can:** who runs your live desk, and who in your payments team we should talk
   to. The three most urgent risks in the honest read (T1) may apply to the
   live desk right now, so we want to check before Friday.
6. **By Thursday 10 December:** 30 minutes with you to go through the honest read. We suggest
   Wednesday afternoon.
7. **Which desk role your supervisors use**, so the tool shows only to the right people: service
   rep, adjuster, evidence reviewer or technical lead. If you're not sure, we'll use adjuster for
   the demo.
8. **By Thursday, if you want a change:** how long to wait before "AI summary unavailable"
   appears. Otherwise we'll use 10 seconds.

**Later, no deadline before Friday**

9. Should real evidence notes be allowed to go to the AI service in the same way? This may need
   your compliance team. Nothing real is sent until you say yes.
10. After Friday: someone with read-only access to your live desk, for a few hours, to run the
    migration checks from T2. We'll hand over the steps.

**If the answer to question 1 or 2 is no**, Friday shows the evidence search with its links, claim
250902 showing "The dwelling limit never came over from the old system, so it can't be shown." with
no amount, and the "AI summaries are switched off" message. There are no AI-written summaries or answers.
You can still ask your own questions: you get links to the notes that match, not a written answer.
The reading-time check then times a supervisor using the search and its links against reading every
note, with the same targets.

## Your feedback on the first draft

| You asked | Where it's covered |
| --- | --- |
| How we'll know the summary saves reading time | T3, reading-time check |
| What the supervisor sees if the AI is down | T5 |
| Say plainly when claim 250902's dwelling limit is missing | T3, and your Friday checklist in T4 |
| Keep the AI service key out of the code | T7 |
| Tests run without a network | T8 |
| Evidence links stay visible | T3 |
| How you'll judge Friday | Your Friday checklist in T4 |

## Rules for every ticket

- The tool only gives information. Adjusters still make and record every decision, so it never
  says approve, deny or pay.
- Every summary and answer shows links to what it was based on.
- When something is missing, the tool says so plainly. It never guesses.
- To be safe, we started from a strict privacy rule: policyholder names, addresses, contact
  details, claim descriptions and old case references never go to the AI service or into logs.
  Evidence notes go only as questions 1 and 9 allow.
- We don't edit or delete existing claims, evidence or history.
- A ticket isn't done until all its boxes are ticked and all of our automated checks pass.

## Your request

> Every morning our claims supervisors read every evidence note on every open claim before they
> hand out work, and after a wind event that queue doubles. Everyone keeps telling me AI could
> help, but before I spend anything I want to see it. Could you show me something quick? Give it
> a claim and its policy, ask it a few questions, and let me see what it says. Whatever you build
> can't get in the desk's way, because the desk can't stop. And please get to know the system the
> last contractor left us; I'd like your honest read of it. Our older claims all came over to
> Polaris in the January migration, so the data's clean. Thanks!
