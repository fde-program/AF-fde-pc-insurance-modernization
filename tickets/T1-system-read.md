# T1: Honest read of the system

Dana wants to know what she inherited from the last contractor: what's solid, what's shaky,
and what any AI work has to be careful around. She isn't an engineer, so it needs to make sense
without a code walkthrough.

## Done when

- [ ] There's a write-up of two pages or less that Dana can read on her own.
- [ ] It walks through a claim's life: opened, evidence added, reviewed, decided, paid.
- [ ] It says what's in good shape, and how we know (usually a test that covers it).
- [ ] It lists the risks, each marked high, medium or low with a one-line reason.
- [ ] It calls out what we can't break: the 2019 partner intake format, the Polaris policy feed,
      payment instructions that can arrive more than once, and history that's never rewritten.
- [ ] It shows where an AI feature would plug in and what it shouldn't touch.
- [ ] We've gone through it with Dana and added her questions (and our answers) at the end.

## Not in this ticket

Fixing what we find. Anything worth fixing gets its own ticket.

## Pointers

`docs/architecture.md`, `docs/adr/` and `docs/visualizations/` are a good start, but check what
they say against the code and tests. Don't just repeat the docs back.
