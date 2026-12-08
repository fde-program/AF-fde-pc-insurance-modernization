# T6: Privacy and safety guardrails

Before this goes anywhere near a real model, or gets shown to anyone beyond Dana, we need to be
able to show it keeps customer details private and stays in its lane.

## Done when

- [ ] Names, addresses and contact details are stripped out before anything goes to a model,
      including when they turn up inside evidence text. There's a test using the seeded records.
- [ ] We've agreed what counts as a "claim narrative" (see the question below) and the code
      follows that decision.
- [ ] AS400 case references never go to a model or into a log.
- [ ] Logs record what happened (claim number, model, cost, how long it took) and nothing about
      the policyholder. There's a test that checks this.
- [ ] Answers with decision wording (approve, deny, pay, settle and so on) get blocked or
      reworded, and a test covers it.
- [ ] Only someone whose role can view claims can use it, and the server checks that. Hiding the
      button isn't enough. (The desk uses a local role picker, not a real sign-in, so this is a
      permission check, not proper identity.)
- [ ] The model API key comes from the environment and is never shown, logged or committed.
- [ ] There's a daily spending cap, and once it's hit the tool switches to the free local
      fallback.
- [ ] We have a short "what it can and can't do" note ready for Dana.

## Question for Dana and Charles

Our rules say claim narratives never go to a model. But T3 answers questions from the evidence
notes, and those are written as narrative ("the vehicle was stationary at the sign..."). If
evidence notes count as narratives, a live model can't answer anything and T3 stays on the local
fallback. We need a decision before T3 uses a live model: does "narrative" mean the claim's own
summary only, or the evidence notes too?

## Not in this ticket

A full security audit or a legal privacy review.

## Pointers

This has to land before T3 uses a live model. The project rules are in `CLAUDE.md` (arriving with
PR #1). The role checks are in `app/auth.py`, and `docs/roles-and-security.md` covers most of
the rest.
