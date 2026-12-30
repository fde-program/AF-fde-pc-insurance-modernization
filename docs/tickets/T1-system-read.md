# T1: Honest read of the system

## User story

As the Claims Operations Director, I want a plain-English account of what I inherited, so that I know what's solid, what's risky and what AI work must avoid.

## Working assumption (open)

Dana asked on 24 Dec for a working assumption in each ticket, marked open. These hold until
she answers; none is a decision.

- Question 6 (30 minutes with Dana): until then, the honest read stands as written and "Questions
  from Dana" stays empty. Nothing built depends on it.
- Question 5 (who runs the live desk): until we know, we assume the three most urgent risks apply
  to the live desk, and the three no-code steps in the risk-fix proposal are the safe default.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Re-checked box by box on 22 Dec 2026: 6 of 7 done; the open boxes say why.

Status on 9 Dec: In review

Pull requests:

- [PR #10](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/10): the honest read (open, into dev)
- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)

## Background

Dana wants to know what she inherited from the last contractor: what's solid, what's shaky,
and what any AI work has to be careful around. She isn't an engineer, so it needs to make sense
without a code walkthrough.

## Done when

- [x] There's a write-up Dana can read in about ten minutes, with a short version up front that
      says where the desk stands, the top risks and what happens next. (docs/system-read.md, "The
      short version")
- [x] It walks through a claim's life: opened, evidence added, reviewed, decided, payment
      instruction sent. (docs/system-read.md, "How a claim moves through the desk")
- [x] It says what's in good shape, and how we know (usually a test that covers it).
      (docs/system-read.md, "What's in good shape")
- [x] It lists the risks, each with a severity and a one-line reason, and checks them by running
      the desk where possible. (docs/system-read.md, "Risks"; ones reproduced are marked "seen")
- [x] It calls out what we can't break: the 2019 partner intake format, the Polaris policy feed,
      payment instructions that can arrive more than once, and history that's never rewritten.
      (docs/system-read.md, "What we can't break")
- [x] It shows where an AI feature would plug in and what it shouldn't touch.
      (docs/system-read.md, "Where AI would plug in")
- [ ] We've gone through it with Dana and added her questions (and our answers) at the end.
      (Waiting on Dana: question 6, her 30 minutes. "Questions from Dana" in docs/system-read.md is still empty)

## Not in this ticket

Fixing what we find. After Friday we'll propose fixes for the serious risks, with rough effort,
for Dana to prioritise. Update 23 Dec: the proposal is
[docs/risk-fix-proposal.md](../risk-fix-proposal.md), covering all twelve risks.

## Pointers

The write-up is `docs/system-read.md`. `docs/architecture.md`, `docs/adr/` and
`docs/visualizations/` are a good start, but check what they say against the code and tests.
