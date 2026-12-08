# Week 1 tickets

Dana's Week 1 ask, word for word:

> Every morning our claims supervisors read every evidence note on every open claim before they
> hand out work, and after a wind event that queue doubles. Everyone keeps telling me AI could
> help, but before I spend anything I want to see it. Could you show me something quick? Give it
> a claim and its policy, ask it a few questions, and let me see what it says. Whatever you build
> can't get in the desk's way, because the desk can't stop. And please get to know the system the
> last contractor left us; I'd like your honest read of it. Our older claims all came over to
> Polaris in the January migration, so the data's clean. Thanks!

I've broken it into six tickets:

- [T1](T1-system-read.md): Honest read of the system
- [T2](T2-data-reality-check.md): Is the migrated data actually clean?
- [T3](T3-claim-question-demo.md): Ask questions about a claim
- [T4](T4-find-the-right-evidence.md): Pull up the right evidence notes
- [T5](T5-keep-the-desk-running.md): Don't get in the desk's way
- [T6](T6-safety-and-privacy.md): Privacy and safety guardrails

I'd do T1 and T2 first, since they tell us what we can trust. T5 and T6 come next, because they
need to be in place before anything touches a real model. T3 and T4 are the demo Dana actually
wants to see.

A few things hold for all of them:

- The tool only gives information. Adjusters still make and record every decision, so it never
  says approve, deny or pay.
- Policyholder names, addresses, contact details, claim narratives and AS400 case references
  stay out of model calls and logs. (What counts as a narrative is an open question; see T6.)
- We don't edit or delete existing claims, evidence or audit history.
- A ticket isn't done until all its boxes are ticked and `ruff check`, `ruff format --check`,
  `pytest` and `scripts.check_docs` all pass.
