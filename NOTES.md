# My notes

## Week 1, Day 1: the context window

**1. Something I now get as a context-window thing**

The model doesn't actually "remember" anything. Whatever it knows for a call has to be in the window as text. So when it can summarize a long policy, that's only because the policy fit in the window. Same model, different window, different answer.

**2. A failure I'd now blame on the window before the model**

A chat that starts fine and then "forgets" the formatting rules halfway through. That's the history getting re-sent every turn until it overflows and the oldest stuff (the rules) gets pushed out. I wouldn't jump to "we need a bigger model", I'd pin the rules in the system prompt and trim or summarize old turns.

**3. Where a token budget would save the client money**

For Juniper Vale, if we summarize evidence notes for supervisors, we don't need to send every note and the whole claim history on every call. Send only the fields the summary needs, cap the retrieved notes, and leave a fixed amount of room for the answer. Less input per claim, and on a surge morning with double the queue that adds up fast. It also keeps things like policyholder details and the AS400 case reference out of the prompt and the logs.

## Juniper Vale: first thoughts on Dana's ask

- What she wants this week: give it a claim and its policy, ask a few questions, see what it says.
- Things I want to ask Dana before building:
  - Which claims should the demo use, and what questions do supervisors actually ask every morning?
  - What counts as a "good" summary for her team?
  - What data is off limits for the model (policyholder details, AS400 refs)?
- Things to look at in the repo: the contractor's placeholder summary, and claim JVM-CL-250902's coverage snapshot (dwelling limit).

## Week 1, Day 3: prompt engineering

Full notes: [notes/day3-prompt-engineering.md](notes/day3-prompt-engineering.md). Engineered prompt
`evidence-summary/v1` (5 parts labelled), JSON schema, deterministic output gate, 3 eval inputs
(normal, unmigrated 250902, prompt injection) and `scripts/ask_claim.py` demo.

## Week 1, Day 4: tokens and guardrails

Full notes: [notes/day4-tokens-and-guardrails.md](notes/day4-tokens-and-guardrails.md). Refusal check
first, one bounded retry with the problems fed back, cache-friendly prompt prefix (tested), per-call
cost, and the 250902 "missing figure is said, not made up" guardrail.
