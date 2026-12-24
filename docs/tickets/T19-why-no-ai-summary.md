# T19: Say why there's no AI summary

## User story

As an adjuster, when the AI text is missing, I want to see the reason, so that I know whether
to wait, carry on, or ask for more AI budget.

## Status

Done (21 Dec): reasons in `app/modernization/claim_summary.py`, tests in
`tests/test_t19_no_summary_reason.py`. From the client feedback at the 21 Dec demo.

## Done when

- [x] Instead of only "No AI summary", the label gives one reason: switched off, no key, too
      slow, service down, daily budget reached, or held back by our checks.
- [x] Each reason has a test.
- [x] The reason never includes claim details, prompt text or error internals.
- [x] "Daily budget reached" is counted per day, so Dana can see how often it happens: "AI summaries today" on the
      System evidence page.
