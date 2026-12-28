# T34: What one storm claim costs, photos and reruns included

## User story

As the finance partner, I want to see what one storm claim costs, photos and reruns included, and
which claims the cheap model handles on its own, so that I can budget the next storm.

## Status

Draft, 27 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **1 hour**.

## What changes

- A plain-code cost report, `scripts/storm_cost.py`, that reads the runner's per-claim spend and
  our photo results. Per claim: model calls, tokens in and out, dollars, photos looked at, reruns
  (reply, paper and return jobs), retries, and whether the cheap model handled it alone (no photo
  sent to a person as unclear). The storm total for the claims run is at the bottom.
- Written to `docs/week4/storm-cost.md` with the price list and date used.

## Our estimate before running (27 Dec, to be replaced by measured figures)

- Plain-code checks cost nothing. Only photos cost money: one cheap call each, about 1,800 tokens in
  (picture plus instructions) and 100 out.
- The 40 claims with photos have 83 photos, about 2 each. At Nova Lite list prices ($0.06 per
  million in, $0.24 per million out), a claim's photos cost about $0.0003.
- Claims with no photos cost $0 in model calls.
- The whole storm (100 claims, 83 photos, plus about one rerun in five): about $0.02.
- Worst case per claim, at the 20,000-token cap: about $0.005 (all of it as output, the dearest
  case). For 100 claims all at the cap: about $0.50. That cap is what finance budgets against.
- A second look on a stronger model is backlog. If Frank adds one, its price changes these figures
  and T34 is rerun.

## Done when

- [ ] Given a replay of the 12 claims with a fake model that reports fixed token counts, when the
      report runs, then each claim's total equals the sum of its calls, reruns included, and each
      call row names the step that made it (`photo_look`).
- [ ] Given a claim where no photo came back `unclear`, then it is listed as "cheap model only"; a
      claim with one unclear photo is listed as "sent to a person".
- [ ] Given a timeout then a success on one photo, then the claim shows two calls and both are
      counted in its total.
- [ ] Given the 12-claim replay, then the report shows the storm total and the worst case at the
      cap.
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

- Q for Frank and finance: do they want a second look on a stronger model at all, and at what price?
  Until then unclear photos go to a person, which costs nothing in model calls.
