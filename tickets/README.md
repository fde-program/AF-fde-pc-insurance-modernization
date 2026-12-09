# Plan for Friday's demo

Your request, in full, is at the end of this page.

## The plan

Friday, 11 December, is the demo: you pick a claim, read a short summary, ask questions and get
answers with links to the evidence (T3, T4). All claims in the demo are made up: the five in the
copy of the desk we were given, plus five storm claims we're writing to look like a typical
morning after a wind event. No real policyholder data is used.

T5 to T8 are the safety work that has to be in place before the demo uses a real AI service; each
is small. T1, the honest read of the system, is written and waiting to go through with you. T2
runs alongside. If time runs short, T2's report comes the week after; the safety work in T5 to
T8 doesn't slip. If the reading-time check can't run on Thursday, Friday shows everything else
and the timing follows the next week. If the new evidence search isn't ready, Friday uses
today's word-matching search and we show you where it misses; the new search follows the next
week. Anything beyond the demo waits until you've seen it.

- [T1](T1-system-read.md): Honest read of the system
- [T2](T2-data-reality-check.md): How complete is the migrated data?
- [T3](T3-claim-question-demo.md): Summarise a claim and answer questions about it
- [T4](T4-find-the-right-evidence.md): Find the right evidence notes, and **your Friday
  checklist**
- [T5](T5-keep-the-desk-running.md): Don't get in the desk's way
- [T6](T6-safety-and-privacy.md): Privacy and safety guardrails
- [T7](T7-model-key-out-of-code.md): Keep the AI service key out of the code
- [T8](T8-tests-without-network.md): Tests run without a network

## What we need from you

**This week** (question 5 is the most urgent)

1. **By 5 pm Wednesday 9 December:** for Friday only, may we send the made-up claims' evidence notes
   to the AI service, with names, addresses and contact details removed? Nothing real is
   involved.
2. **By 5 pm Wednesday 9 December:** the AI service costs money. The expected cost of the demo and a
   suggested daily spending cap are in the [cost estimate](../docs/cost-estimate.md): about $20 in
   total, a $20 daily cap and a hard stop at $50. Nothing is spent until you agree.
3. **By 5 pm Wednesday 9 December:** are these the right targets? A supervisor decides what each
   claim needs next and how urgent it is, once from the summary and once from reading every note.
   We'd call it a success if both agree on at least four of five claims and the summary route takes
   no more than half the time.
4. **One supervisor for one hour on Thursday 10 December**, for that check. We suggest 2 to 3 pm,
   after the morning hand-out; any time works.
5. **Today, Tuesday 8 December, if you can:** who runs your live desk, and who in your payments
   team we should talk to. The three most urgent risks in the honest read (T1) may apply to the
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

**If the answer to question 1 or 2 is no**, Friday shows the evidence search with its links, the
answer "Dwelling limit not found: it was not migrated from the old system." when you ask about
claim 250902's dwelling limit, and the "AI summary unavailable" message. There are no
AI-written summaries or answers. You can still ask your own questions: you get links to the
notes that match, not a written answer. The reading-time check then times a supervisor using the
search and its links against reading every note, with the same targets.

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
