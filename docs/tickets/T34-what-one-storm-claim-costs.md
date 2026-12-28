# T34: What one storm claim costs, photos and reruns included

## User story

As the finance partner, I want to see what one storm claim costs, photos and reruns included, and
which claims code handles and which go to a person, so that I can budget the next storm.

## Status

Draft, 27 Dec. Sent back by Bea 28 Dec 12:42: "bring it in line with T30". Revised 28 Dec: this
week no photo is judged by the model (T30), so the report shows 0 photo calls and $0 for photos.
To Bea again. Estimate: **1 hour**.

## What changes

- A plain-code cost report, `scripts/storm_cost.py`, that reads the runner's per-claim spend and
  our photo results. Per claim: model calls, tokens in and out, dollars, photos checked, reruns
  (reply, paper and return jobs), retries, and who judged each photo: code or a person (as in
  T30). The storm total for the claims run is at the bottom.
- **This week:** the program's model gateway takes no images (T30), so no photo goes to a model.
  Each claim's cost is code checks only: 0 photo model calls, $0 for photos.
- Each claim is sorted as "judged by code" (every photo was settled by a code check, such as RB-7811
  P24 "too dark") or "went to a person" (at least one photo went to the adjuster with "the photo is
  clear enough to read; whether it shows the damage is for the adjuster").
- Written to `docs/week4/storm-cost.md` with the date used, and a line saying no photo model calls
  were made this week.

## For when a route takes images (not this week)

These figures are an estimate for later. They apply only once a gateway route takes images and
the model call in T30 is switched on.

- Plain-code checks cost nothing. Only photos would cost money: one cheap call each, about 1,800
  tokens in (picture plus instructions) and 100 out.
- The 40 claims with photos have 83 photos, about 2 each. At Nova Lite list prices ($0.06 per
  million in, $0.24 per million out), a claim's photos would cost about $0.0003.
- The whole storm (100 claims, 83 photos, plus about one rerun in five): about $0.02.
- Worst case per claim, at the 20,000-token cap: about $0.005 (all of it as output, the dearest
  case). For 100 claims all at the cap: about $0.50. That cap is what finance budgets against.
- A second look on a stronger model is backlog. If Frank adds one, its price changes these figures
  and T34 is rerun.
- Once the route exists, one real run of the 12 claims (by hand, within the day's budget) replaces
  this estimate with measured figures.

## Done when

- [ ] Given a replay of the 12 claims this week, when the report runs, then every claim shows 0
      photo model calls and $0 for photos, and the storm total for photos is $0.
- [ ] Given RB-7811 (P24 "too dark" by code; P25 and P26 to a person), then it is listed as "went
      to a person", and each photo row says who judged it: code or a person.
- [ ] Given a claim whose photos were all settled by code checks (test fixture), then it is listed
      as "judged by code".
- [ ] Given a claim with no photos, then it shows 0 calls and $0.
- [ ] Given each claim's total, then it equals the sum of its rows, reruns included.
- [ ] Given the report, then it lists submission ids and numbers only: no name, address or
      narrative.
- [ ] Given the report, then the model-cost figures appear only under "for when a route takes
      images", never as this week's cost.

## No case

- With the model off (as it is this week for photos), the report shows every claim at $0 for
  photos and says no photo was sent to a model.

## Failure case

- A call with no token count (a provider that doesn't report usage, once a route exists) is counted
  as "unknown", shown as such, and never as $0.

## Open

- Q for Frank and finance: do they want a second look on a stronger model at all, and at what price?
  Until then unclear photos go to a person, which costs nothing in model calls.
