# Week 4 tickets: storm claims, checked in the background

The ask (Week 4, from the claims operations sponsor): build on last week's assistant so each storm
file is complete and anything odd is flagged before an adjuster opens it, all in the background.
Two things don't move: only an adjuster decides a claim, and nothing a customer didn't mean to
send reaches the AI. Frank Delaney (storm response) is the client lead; Bea Lindqvist (claims
intake) signs the tickets. The pull request to main is due Thursday 31 December at noon. "An
adjuster can question a flagged claim" is due Tuesday 5 January. Steps, marks and limits:
[step list](../week4/step-list.md). Developer's plan: [build plan](../week4/build-plan.md).

**Status: draft, revised 27 Dec after our reviewer's pass, and 28 Dec after Dana's Week 4 email
(T37, T38 added) and Frank's chat answers (28 Dec; each is in its ticket under "Answered").** Sent to Bea Lindqvist for sign-off on
Monday 28 December, after Frank's first pass. Bea approved T26 to T33, T35 and T38 that day and
sent back T34, T36 and T37. She approved the revised T34 and T36 the same day, and sent T37 back
on its limits (1 request a day per claim, 3 per claim in all); the revised T37 went back to her.

**Changed 29 Dec, after Bea's email "Changes to your storm tickets" (3:26 PM) and Dana's rule update
(same minute).** Bea asks for two assistants on top of the fixed checks, which all stay: a file
assistant that gets the file complete (T29, T37) and a review assistant that follows up what doesn't
add up (T31), kept apart. The review assistant's look-ups from T35 move to Thursday; the adjuster's
own questions stay on 5 Jan. T36's storm morning moves to 5 Jan. The AI may now read the made-up
claims, notes and papers with personal details taken out. Design: [two assistants](../week4/assistants.md).
Each changed ticket has a "Changed 29 Dec" section. T27, T29, T30, T31, T34, T35, T36 and T37 go to Bea
again on the morning of Wed 30 Dec. T26, T28, T32, T33 and T38 are unchanged.

| Ticket | What it is | Hours | Bea's verdict | Status (28 Dec) |
| --- | --- | --- | --- | --- |
| T26 | [Start from what works, and say what doesn't](T26-start-from-what-works.md) | 0.5 | Approved by Bea, 28 Dec | Draft |
| T27 | [A storm review that runs in the background, with every step on record](T27-storm-review-graph.md) | 3 | Approved by Bea, 28 Dec | Draft |
| T28 | [Only masked photos reach the model; originals stay with the adjuster](T28-only-masked-photos-reach-the-model.md) | 1 | Approved by Bea, 28 Dec | Draft |
| T29 | [Is the file complete? Say what's missing and draft the ask](T29-is-the-file-complete.md) | 1.5 | Approved by Bea, 28 Dec | Draft |
| T30 | [Does the photo show what the customer reported? Code checks first, then the model looks, unclear to a person](T30-does-the-photo-show-the-damage.md) | 2 | Sent back 28 Dec (the gateway takes photos); revised 29 Dec, to Bea again | Draft |
| T31 | [Flag what doesn't add up, with plain code and the source for each flag](T31-flag-what-does-not-add-up.md) | 3 | Approved by Bea, 28 Dec | Draft |
| T32 | [A reply mid-check keeps the work done, and a restart repeats nothing](T32-reply-mid-check-and-restart.md) | 1.5 | Approved by Bea, 28 Dec | Draft |
| T33 | [Holds only the setter lifts, and limits that send odd cases to a person](T33-holds-and-limits.md) | 2 | Approved by Bea, 28 Dec | Draft |
| T34 | [What one storm claim costs, photos and reruns included](T34-what-one-storm-claim-costs.md) | 1 | Approved by Bea, 28 Dec (after the T30 fix) | Draft |
| T37 | [Ask the customer for a missing photo or paper on its own, within limits](T37-ask-the-customer-for-a-missing-item.md) | 2.5 | Sent back 28 Dec (Bea's limits: 1 a day, 3 per claim); revised, to Bea again | Draft (new, Dana 28 Dec) |
| T38 | [Read the policy as it stood on the day of the loss](T38-policy-as-it-stood-on-the-loss-date.md) | 1 | Approved by Bea, 28 Dec | Draft (new, Dana 28 Dec) |
| T36 | [Replay a storm morning, with one photo dropped in live](T36-replay-a-storm-morning.md) | 2 | Approved by Bea, 28 Dec (after the revision) | Draft |
| T35 | [An adjuster can question a flagged claim](T35-question-a-flagged-claim.md) (due Tue 5 Jan) | 4 | Approved by Bea, 28 Dec | Draft, after the 31 Dec pull request |

T26 to T34 and T36 to T38 come to 21 build hours. Add 1.5 hours for the pull request's Design
part (one defense line per choice: choice, client fact, ruled out, cost, guard), the readout and
the deck, 0.5 hours for the one real-model run, and 1 hour for a review pass before pushing:
**24 hours to Thursday 31 December at noon. That is more than fits comfortably.** Much of T27 to
T34 is already built, so less is left than the total, but it is tight. The second look on a
stronger model is in the backlog. If we are behind on Wednesday evening, we cut in this order and
say so in the pull request: T36's real-model switch; T33's model and send switches as a page (an
environment setting instead); T31's cross-claim invoice and safety rows; T37's quiet hours (Bea's
1-a-day and 3-per-claim limits, the 48-hour rule, stop on arrival and no send on a flagged claim stay). The
storm-morning demo is Monday 4 January. T25 (who opened which claim) is in the
Week 3 table below, to build after Week 3.

Frank's answers (28 Dec), in short. Working assumptions unless marked: a file is complete with
an estimate or an invoice (T29, Frank holds to it); code checks photo quality first, then the
model looks and anything unclear goes to a person (T30, revised after Bea's 28 Dec correction); a safety risk is first on the storm lead's
morning list (T31); a hold waits for its setter, and the morning list says who (T33); limits,
re-checks and request limits are our call (T27, T32, T33, T37); the live drop on 4 Jan is RB-7811's
P25 (T36); the bridge stays as it is (T38). The coverage-change date is a working assumption: not in
the data, the adjuster's timeline notes stay the source (Frank, 28 Dec; Theo can't be reached, T31). Still open: the
request channel and signer (T37). Nadia, 28 Dec: a second person checking each box list is the
minimum before any photo goes out, and her T28 check is closed; for T37 she asked for a test that
the send records hold no names, addresses or message text (added).

What wasn't working (details in T26): nine tests in `tests/test_claims_set.py` broke when the pack
went in (`table agent_drafts already exists`); fixed in 8164be4. Still open: the Week 2 policy search can't see the policy
documents of 70 of the 100 storm homes; the Week 3 assistant works on claim numbers, while the
storm files use submission ids.

### Backlog (waits, with the reason)

| Item | Why it waits | Touches |
| --- | --- | --- |
| T35, adjuster can question a flagged claim | Due Tue 5 Jan; scoped and in the table above | A record of who did what (rejections with reasons); personal data kept out of prompts |
| A second look on a stronger model for unclear photos | Waits on a gateway route that takes images, and on Frank naming the model and price; this week a person judges the damage | Spend limits |
| Stopping the runner itself for every claim (beyond the model switch in T33) | One runner, stopped by hand today; a stop button needs a sign-in and a log | Who can stop the work; a record of who did what |
| A detector that proposes mask boxes (for example Amazon Rekognition), checked by a person | Second project. Today a person lists every box | Personal data reaching a model |
| Near-duplicate photos (cropped, resized, re-saved) | Second project. Today only the exact same file is caught (RB-7805, RB-7809) | |
| Reading the paper page images in `storm/papers/` | The structured fields already hold dates and totals; the images may hold names, so they stay with the adjuster | Personal data reaching a model |
| A real customer channel for T37's requests (email, text or portal) | This week requests go to a local outbox; the channel waits on Frank | Who can stop the work; a record of who did what; personal data (the channel needs contact details the pipeline never holds) |
| The v1 bridge checking the policy on the loss date, not today's mirror (RB-7804) | Frank, 28 Dec: the bridge stays as it is; RB-7804 goes to a person (T38) | |
| Someone other than the setter lifting a hold (cover when the adjuster is away) | Frank, 28 Dec: the claim waits for the setter; the morning list says who | Who can stop the work; a record of who did what |
| Coverage raised just before the storm (RB-7813, RB-7819) | Working assumption: the date isn't in the mirror data (Frank, 28 Dec); the adjuster's timeline notes stay the source; built if Theo says the mirror holds it | |
| More than one runner process at a time | One runner is enough for 100 claims; two need a per-claim lock | Spend limits (two runners could pass one claim's cap together) |
| A daily spend limit across all claims, on top of the per-claim cap | Per-claim cap and the day's 1,000-call limit hold for this week | Spend limits |
| LangSmith tracing (Day 4) | Not needed for this week's pull request; a key never goes in code | Personal data in logs (traces hold ids only) |
| The client's report page records the name it was started with (`--adjuster`), not a sign-in | Fine for the demo; T35 takes who decided from the app's sign-in | A record of who did what |
| T24, trace a refused attempt; T25, who opened which claim | Approved in Week 3, to build after it | Who can stop the work; a record of who did what |
| Week 5 `records/` folder | Arrives with Week 5 | |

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
| T24 | [Trace a refused attempt to turn a draft down or decide an agent change](T24-trace-a-refused-attempt.md) | Approved (23 Dec) | Approved again 24 Dec (system accounts; approval decisions); to build after Week 3; asked by Kwame |
| T25 | [Record who opened which claim](T25-record-who-opened-which-claim.md) | Approved (23 Dec) | Approved again 24 Dec; to build after Week 3; asked by Dana |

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
