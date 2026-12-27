# T34: What one storm claim costs, photos and reruns included

## User story

As the finance partner, I want to see what one storm claim costs, photos and reruns included, and
which claims the cheap model handles on its own, so that I can budget the next storm.

## Status

Draft, 27 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **1 hour**.

## What changes

- A plain-code cost report, `scripts/storm_cost.py`, that reads the runner's per-claim spend and
  our photo results. Per claim: model calls, tokens in and out, dollars, photos looked at, reruns
  (reply and return jobs), and whether the cheap model handled it alone.
- Written to `docs/week4/storm-cost.md` with the price list and date used.

## Our estimate before running (27 Dec, to be replaced by measured figures)

- Plain-code checks cost nothing. Only photos cost money: one cheap call each, about 1,800 tokens in
  (picture plus instructions) and 100 out.
- The 40 claims with photos have 83 photos, about 2 each. At Nova Lite list prices ($0.06 per
  million in, $0.24 per million out), a claim's photos cost about $0.0003. A second look on the
  stronger model costs far more per photo, so the number of second looks drives the cost.
- Claims with no photos cost $0 in model calls.

## Done when

- [ ] Given a replay of the 12 claims with a fake model that reports fixed token counts, when the
      report runs, then each claim's total equals the sum of its calls, reruns included, and each
      call row names the step that made it (`photo_look` or `second_look`).
- [ ] Given a claim where every photo stayed with the cheap model, then it is listed as "cheap model
      only"; a claim with one second look is not.
- [ ] Given a claim with no photos, then it shows 0 calls and $0.
- [ ] Given the report, then it lists submission ids and numbers only: no name, address or
      narrative.
- [ ] After one real run of the 12 claims (by hand, within the day's budget), the measured figures
      replace the estimate above.

## No case

- With the model off, the report shows every claim at $0 and says no model was used.

## Failure case

- A call with no token count (a provider that doesn't report usage) is counted as "unknown", shown
  as such, and never as $0.

## Open

- Q for Frank and finance: which stronger model may we use for the second look, and at what price?
  The cost figure depends on it.
