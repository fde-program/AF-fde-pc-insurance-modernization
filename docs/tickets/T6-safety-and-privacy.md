# T6: Privacy and safety guardrails

## User story

As the Claims Operations Director, I want customer details kept private and the AI kept in its lane, so that we can show it is safe before it goes near real data.

## Working assumption (open)

Dana asked on 24 Dec for a working assumption in each ticket, marked open. These hold until
she answers; none is a decision.

- Questions 1 and 9 (notes to the AI service): taken as no, so no evidence notes go to the model.
- Question 2 (spending): a $20 daily cap, as built and tested; the $50 limit for the whole demo
  is from the cost estimate. Nothing is spent on the live model until Dana agrees.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Re-checked box by box on 22 Dec 2026: 7 of 11 done; 8 of 11 on 23 Dec (T7 done). The open boxes say why.

Status on 9 Dec: In progress. Names, addresses, contact details and old case references are removed before anything is sent, a check refuses to send if any remain, and decision wording is blocked in answers. Logging, the role check and the spending cap are not built yet. Sending evidence notes to the AI is **waiting on Dana** (question 1); nothing is built on it until she answers. While building, the made-up demo claims were already run through the AI service in our own account, with personal details removed; that has stopped until she answers.

Pull requests:

- [PR #7](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/7): privacy scrubbing, pre-send check and output check (open, into dev)
- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)

## Background

Before this goes anywhere near a real AI model, we need to be able to show it keeps customer
details private and stays in its lane.

## Done when

- [x] Names, addresses and contact details are removed before anything goes to the model,
      including when they turn up inside evidence notes. The claim's loss location counts as an
      address. (app/modernization/evidence_prompt.py `_scrub` and `privacy_problems`; tests/test_carry_forward_week1.py)
- [x] A test proves it: it adds a note containing a policyholder's name and address from the
      sample data, and checks neither reaches the model. (tests/test_carry_forward_week1.py, seed name, address and loss location test)
- [x] Claim descriptions and old case references never go to the model or into a log. (app/modernization/evidence_prompt.py; log test in tests/test_claim_summary.py)
- [ ] **Waiting on Dana's answer to question 1; not built until she answers.** Evidence notes go
      to the model only if Dana has said yes (question 1 for the made-up demo claims, question 9
      for real claims), and only with personal details removed. (Waiting on Dana: question 1)
- [ ] If Dana says yes to question 1 or 9, the privacy rule in our project instructions
      (`CLAUDE.md`) is updated first to record the exception: which claims, and that personal
      details are removed. (Waiting on Dana: questions 1 and 9)
- [x] Logs record what happened (claim number, model, cost, how long it took) and nothing about
      the policyholder. There's a test that checks this. (log line test in tests/test_claim_summary.py)
- [x] Summaries and answers with decision wording (approve, deny, pay, settle and so on) get
      blocked or reworded, and a test covers it. (tests/test_evidence_prompt.py, decision-word tests)
- [x] Only someone whose role is allowed to use it can, and the server checks that. Hiding the
      button isn't enough. (The desk has no real sign-in yet, so this is a permission check, not
      proof of who the person is.) (server check in app/routes/web.py; test tests/test_claim_summary.py)
- [x] The AI service key is handled as T7 describes. (T7 is done: 7 of 7, 23 Dec)
- [ ] There's a daily spending cap, agreed with Dana (question 2). Once it's hit, AI summaries
      pause and supervisors see the "AI summary unavailable" message from T5. (Waiting on Dana: question 2; the cap is built and tested, $20 suggested in docs/cost-estimate.md)
- [x] We have a short "what it can and can't do" note ready for Dana. ([what-it-can-and-cannot-do.md](../what-it-can-and-cannot-do.md))

## Questions for Dana

To be safe, we started from a strict rule: no policyholder details or claim descriptions go to
the AI service. But answering questions depends on the evidence notes, which read like
descriptions too ("the vehicle was stationary at the sign..."). So we need two decisions:

- **Question 1, waiting on Dana:** for Friday only, may the made-up claims' evidence
  notes go to the AI service, with names, addresses and contact details removed? Nothing real is
  involved.
- **Question 9, no deadline before Friday:** should the same apply to real evidence notes? This
  may need your compliance team. Nothing real is sent until you say yes.

If the answer to question 1 or 2 is no, Friday shows the evidence search with its links, claim
250902 showing "The dwelling limit never came over from the old system, so it can't be shown." with
no amount, and the "AI summary unavailable" message. There are no AI-written summaries or answers.
You can still ask your own questions: you get links to the notes that match, not a written answer.
The reading-time check then times a supervisor using the search and its links against reading every
note, with the same targets.

## Not in this ticket

A full security audit or a legal privacy review.

## Pointers

T5 to T8 all have to land before T3 uses a live model. The project rules are in `CLAUDE.md`, added
in [pull request #1](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/1),
which is waiting for review. The role checks are in `app/auth.py`, and
`docs/roles-and-security.md` covers most of the rest.
