# T35: An adjuster can question a flagged claim (due Tue 5 Jan)

## User story

As an adjuster, I want to see why a claim was flagged and ask follow-up questions about it, then
reject the flag with a reason if it's wrong, so that I trust the flags and nothing is decided
without me.

## Status

Draft, 27 Dec. **Due Tue 5 Jan 2027**, not part of the 31 Dec pull request. Scoped now so Bea can
sign it with the rest. Estimate: **4 hours**. Step 19 in the [step list](../week4/step-list.md).

## What changes

Part 1, plain code (built first):

- Each flag shows its rule, the values it compared, and the source paper or photo.
- The adjuster can reject it with a reason (`report.py` already does this). Who rejected it, when
  and why are kept. A rejected flag goes back to its step at most twice, then stays with the
  adjuster.

Part 2, the one agent (built on Week 3's claim agent):

- The adjuster asks a follow-up in plain words. The agent picks read-only tools: the claim's
  findings, its papers' fields, past claims on the policy, work records and maker notices.
- Tools return ids and fixed facts only. No name, address, narrative or paper body goes to the
  model. Who is asking comes from the sign-in.
- It has no tool that writes, sends or decides. Answers state facts and name their source.

## Done when

- [ ] Given RB-7833's invoice flag, when the adjuster opens it, then the page shows both copies of
      INV-3105, both totals and the dates they arrived.
- [ ] Given the adjuster rejects the flag with "Glazier confirmed the second total by phone", then
      who, when and the reason are stored, and a `return` job reaches the paper check step.
- [ ] Given a fake model that asks for the past claims tool, when the adjuster asks "any past claim
      on this roof?" for RB-7812, then the trace shows the tool ran and the answer names the June
      2026 claim by number.
- [ ] Given a fake model that asks for a tool that doesn't exist or for another claim, then it is
      refused and nothing is read (like Week 3's T17 test).
- [ ] Given any answer, then it has no approve, deny or pay words and no policyholder detail.

## No case

- A claim with no flags shows "nothing flagged" and offers no questions.

## Failure case

- No model, or the budget used up: Part 1 still works, and the question box says why it's off.

## Open

- Q for Bea: should edits to a finding and repeat findings across reruns be part of this week, or
  of 5 Jan? Working assumption: edits use `report.py` as it is this week; repeat-finding rules wait
  for 5 Jan.
