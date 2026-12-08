# Week 1 tickets

Dana's Week 1 ask, word for word:

> Every morning our claims supervisors read every evidence note on every open claim before they
> hand out work, and after a wind event that queue doubles. Everyone keeps telling me AI could
> help, but before I spend anything I want to see it. Could you show me something quick? Give it
> a claim and its policy, ask it a few questions, and let me see what it says. Whatever you build
> can't get in the desk's way, because the desk can't stop. And please get to know the system the
> last contractor left us; I'd like your honest read of it. Our older claims all came over to
> Polaris in the January migration, so the data's clean. Thanks!

## The plan

Friday, 11 December, is the demo: you pick a claim, read a short summary, ask questions and get
answers with links to the evidence (T3, T4). T5 to T8 are the safety work that has to be in place
before the demo uses a real AI model; each is small. T1, the honest read of the system, is
written and waiting to go through with you. T2 runs alongside. Anything beyond the demo waits
until you've seen it.

- [T1](T1-system-read.md): Honest read of the system
- [T2](T2-data-reality-check.md): How complete is the migrated data?
- [T3](T3-claim-question-demo.md): Summarise a claim and answer questions about it
- [T4](T4-find-the-right-evidence.md): Find the right evidence notes (includes how you judge Friday)
- [T5](T5-keep-the-desk-running.md): Don't get in the desk's way
- [T6](T6-safety-and-privacy.md): Privacy and safety guardrails
- [T7](T7-model-key-out-of-code.md): Keep the AI service key out of the code
- [T8](T8-tests-without-network.md): Tests run without a network

## What we need from you

1. **By Wednesday 9 December:** may evidence notes, with names, addresses and contact details
   removed, be sent to the AI model? Without a yes, Friday shows the summary panel's "AI summary
   unavailable" message, the evidence search, and the "Dwelling limit not found" check, but no
   written answers. (Details in T6.)
2. Which desk role your supervisors use today: service rep, adjuster, evidence reviewer or
   technical lead. Or do they need a role of their own?
3. One supervisor for about an hour before Friday, for the reading-time check in T3.
4. Whether the reading-time target is right: the same call on at least four of five claims, in
   no more than half the time.
5. Whether 10 seconds is the right wait before the "AI summary unavailable" message appears.

## Your feedback on the first draft

| You asked | Where it's covered |
| --- | --- |
| How we'll know the summary saves reading time | T3, reading-time check |
| What the supervisor sees if the model is down | T5 |
| Say plainly when claim 250902's dwelling limit is missing | T3, and your Friday checklist in T4 |
| Keep the AI service key out of the code | T7 |
| Tests run without a network | T8 |
| Evidence links stay visible | T3 |
| How you'll judge Friday | T4, "How you judge Friday" |

## Rules for every ticket

- The tool only gives information. Adjusters still make and record every decision, so it never
  says approve, deny or pay.
- Every summary and answer shows links to what it was based on.
- When something is missing, the tool says so plainly. It never guesses.
- Policyholder names, addresses, contact details, claim descriptions and old case references
  stay out of AI requests and logs. (Whether evidence notes may go is question 1 above.)
- We don't edit or delete existing claims, evidence or history.
- A ticket isn't done until all its boxes are ticked and all of our automated checks pass.
