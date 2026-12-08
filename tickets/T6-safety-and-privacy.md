# T6: Privacy and safety guardrails

Before this goes anywhere near a real model, or gets shown to anyone beyond Dana, we need to be
able to show it keeps customer details private and stays in its lane.

## Done when

- [ ] Names, addresses, contact details and claim narratives are stripped out before anything goes
      to a model. There's a test using the seeded records.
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

## Not in this ticket

A full security audit or a legal privacy review.

## Pointers

This has to land before T3 uses a live model. The project rules in `CLAUDE.md`, the role checks
in `app/auth.py` and `docs/roles-and-security.md` cover most of what's needed.
