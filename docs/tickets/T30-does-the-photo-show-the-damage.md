# T30: Does the photo show the reported damage? One call per photo

## User story

As an adjuster, I want each storm photo sorted before I open the file (shows the damage, shows
something else, shows nothing useful, too dark), so that I only chase the photos that need it.

## Status

Draft, 27 Dec. To Bea for sign-off Mon 28 Dec. Estimate: **2 hours**. Steps 6 (darkness), 7 and 8 in the
[step list](../week4/step-list.md).

## What changes

- First, plain code in `photo_facts`: a photo whose average brightness is under a cutoff (set on
  our labelled photos) is `too_dark_or_blurred` with no call. RB-7811's P24 should be caught here.
- Then one structured-output call per new masked photo that's left, on the cheap model (Nova Lite on Bedrock, as in
  Week 3). The model is given the masked photo bytes and the reported part label (for example
  "siding"), nothing else: no narrative, no name, no address, no paper text.
- Fixed answers only:
  - `view`: `shows_reported_damage`, `shows_part_no_damage`, `shows_other_damage`,
    `nothing_useful`, `too_dark_or_blurred`, `unclear`
  - `long_standing_signs`: `yes`, `no`, `unclear` (mold, weathered wood, old stains)
  - `stories`: `one`, `two_or_more`, `unclear`; `wall`: `siding`, `brick`, `other`, `unclear`
- A photo the cheap model calls `unclear` goes to a person. No second model this week: a second
  look on a stronger model is backlog until Frank names the model and its price.
- Which answers we trust is set by testing on photos we labelled by hand, not by the model's own
  confidence. A label the cheap model gets right on fewer than 9 in 10 of the known photos is
  treated as `unclear` (sent to a person) until the prompt is fixed.
- Results are stored by masked SHA-256. A rerun, a reply or a return job never pays twice for the
  same photo.
- Retry only on slow, throttled or 5xx (2 tries). The call changes nothing outside, but each
  attempt is spend: it is counted, and the claim's budget is checked again before the retry.

## Known answers (from the photos we looked at, 27 Dec)

| Photo | Claim and reported part | Expected |
| --- | --- | --- |
| STORM-11-P24 | RB-7811, siding | `too_dark_or_blurred` |
| STORM-11-P25 | RB-7811, siding | `shows_reported_damage` |
| STORM-11-P26 | RB-7811, siding | `shows_other_damage` (water on an inside floor) |
| STORM-01-P02 | RB-7801, roof (attic leak) | `shows_part_no_damage` |
| STORM-02-P04 | RB-7802, fence | `shows_reported_damage` |
| STORM-04-P08, P09 | RB-7804, inside wall | `long_standing_signs: yes` (heavy mold) |
| STORM-07-P15 | RB-7807, window (location "Front elevation", report says window) | `stories: one`, `wall: siding` |
| STORM-12-P27 | RB-7812, porch roof | `shows_reported_damage`, `wall: brick` |

The developer labels the other photos of the first 12 claims the same way and the tester checks
them before the cutoff is set. The labels are ours, written down before any model run.

## Done when

- [ ] Given RB-7811 with all three photos on file (a test fixture; in the replay P25 and P26
      arrive with replies) and a fake model that returns the known answers, when the claim runs,
      then `photo_facts` labels P24 `too_dark_or_blurred` with no call, and `steps_ran` shows
      `photo_look` for P25 and P26 only (2 calls).
- [ ] Given a fake model that answers `unclear` for P26, then the report has a "needs a person"
      finding for P26, `steps_ran` shows `photo_look` once for P26, and no second call is made
      (test counts calls).
- [ ] Given P25 already looked at, when RB-7811's reply job runs, then no model call is made for
      P25 (cache by masked hash; test counts calls).
- [ ] Given a model reply outside the fixed labels, or with extra text, then it is discarded, the
      photo is "not looked at by the AI", nothing from the reply reaches the report, and
      `steps_ran` still continues to `complete`.
- [ ] Given the prompt sent, then it holds the masked bytes and the part label only (test inspects
      the fake model's input: no submission id text, no narrative, no paper body).
- [ ] A timeout then a success counts as two calls in the claim's spend.
- [ ] An evaluation script runs the known-answer set against the real model once, by hand, with
      the cost printed, and the result is written to `docs/week4/photo-look-evaluation.md`.

## No case

- No key, model switched off or budget used up: no call is made, each photo is "not looked at by
  the AI; the adjuster looks", and every code check still runs.

## Failure case

- The model times out twice: the photo is "not looked at by the AI", the job finishes, and the
  claim is not marked complete on that photo's strength.

## Open

- Q for Frank: is a one-day-old photo with heavy mold (RB-7804) something he wants flagged as
  "looks older than the storm", or only shown? Working assumption: shown as a fact, not a fraud
  flag.
- Photos are stand-ins from other seasons. A photo's season is never used as evidence; no label
  asks for it.
