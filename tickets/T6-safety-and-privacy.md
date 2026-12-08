# T6: Privacy and safety guardrails

Before this goes anywhere near a real AI model, we need to be able to show it keeps customer
details private and stays in its lane.

## Done when

- [ ] Names, addresses and contact details are removed before anything goes to the model,
      including when they turn up inside evidence notes. The claim's loss location counts as an
      address.
- [ ] A test proves it: it adds a note containing a policyholder's name and address from the sample
      data, and checks neither reaches the model.
- [ ] Claim descriptions and old case references never go to the model or into a log.
- [ ] Evidence notes go to the model only if Dana has said yes (question 1 in the README), and only
      with personal details removed.
- [ ] Logs record what happened (claim number, model, cost, how long it took) and nothing about
      the policyholder. There's a test that checks this.
- [ ] Summaries and answers with decision wording (approve, deny, pay, settle and so on) get
      blocked or reworded, and a test covers it.
- [ ] Only someone whose role can view claims can use it, and the server checks that. Hiding the
      button isn't enough. (The desk has no real sign-in yet, so this is a permission check, not
      proof of who the person is.)
- [ ] The AI service key is handled as T7 describes.
- [ ] There's a daily spending cap. Once it's hit, AI summaries pause and supervisors see the
      "AI summary unavailable" message from T5.
- [ ] We have a short "what it can and can't do" note ready for Dana.

## Question for Dana (needed by Wednesday 9 December)

Our rules already keep claim descriptions away from the AI model. But answering questions depends
on the evidence notes, which are written as descriptions too ("the vehicle was stationary at the
sign..."). May evidence notes be sent to the model once names, addresses and contact details are
removed? If not, Friday's demo shows the evidence search and links but no written summaries or
answers.

## Not in this ticket

A full security audit or a legal privacy review.

## Pointers

This and T7 have to land before T3 uses a live model. The project rules are in `CLAUDE.md`, added
in [pull request #1](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/1),
which is waiting for review. The role checks are in `app/auth.py`, and
`docs/roles-and-security.md` covers most of the rest.
