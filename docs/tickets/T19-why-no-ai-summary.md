# T19: Say why there's no AI summary

## User story

As an adjuster, when the AI text is missing, I want to see the reason, so that I know whether
to wait, carry on, or ask for more AI budget.

## Status

Not started (21 Dec). From the client feedback at the 21 Dec demo.

## Done when

- [ ] Instead of only "No AI summary", the label gives one reason: switched off, no key, too
      slow, service down, daily budget reached, or held back by our checks.
- [ ] Each reason has a test.
- [ ] The reason never includes claim details, prompt text or error internals.
- [ ] "Daily budget reached" is counted per day, so Dana can see how often it happens.
