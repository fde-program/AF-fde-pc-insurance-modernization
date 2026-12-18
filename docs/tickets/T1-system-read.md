# T1: Honest read of the system

## User story

As the Claims Operations Director, I want a plain-English account of what I inherited, so that I know what's solid, what's risky and what AI work must avoid.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). The checklist below has not been re-checked box by box, so the ticket stays open; anything not built is carried forward.

Status on 9 Dec: In review

Pull requests:

- [PR #10](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/10): the honest read (open, into dev)
- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)

## Background

Dana wants to know what she inherited from the last contractor: what's solid, what's shaky,
and what any AI work has to be careful around. She isn't an engineer, so it needs to make sense
without a code walkthrough.

## Done when

- [ ] There's a write-up Dana can read in about ten minutes, with a short version up front that
      says where the desk stands, the top risks and what happens next.
- [ ] It walks through a claim's life: opened, evidence added, reviewed, decided, payment
      instruction sent.
- [ ] It says what's in good shape, and how we know (usually a test that covers it).
- [ ] It lists the risks, each with a severity and a one-line reason, and checks them by running
      the desk where possible.
- [ ] It calls out what we can't break: the 2019 partner intake format, the Polaris policy feed,
      payment instructions that can arrive more than once, and history that's never rewritten.
- [ ] It shows where an AI feature would plug in and what it shouldn't touch.
- [ ] We've gone through it with Dana and added her questions (and our answers) at the end.

## Not in this ticket

Fixing what we find. After Friday we'll propose fixes for the serious risks, with rough effort,
for Dana to prioritise.

## Pointers

The write-up is `docs/system-read.md`. `docs/architecture.md`, `docs/adr/` and
`docs/visualizations/` are a good start, but check what they say against the code and tests.
